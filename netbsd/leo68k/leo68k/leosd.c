/* One synchronous 512-byte block port. Expose only the provisioned root. */
#include <sys/param.h>
#include <sys/systm.h>
#include <sys/device.h>
#include <sys/conf.h>
#include <sys/buf.h>
#include <sys/disklabel.h>
#include <sys/dkio.h>
#include <sys/intr.h>
#include <machine/leo68k_map.h>

extern volatile uint8_t *leo_io;
#define SD(name) leo_io[LEO_SB_SD_##name]
static uint8_t generation;
static bool online;

static int
transfer(unsigned command, unsigned lba, uint8_t *data)
{
    if (!online || SD(GENERATION) != generation || SD(OWNER) != 3 ||
        (SD(STATUS) & 9) != 8)
        return EIO;
    SD(RESET) = 1;
    for (unsigned i = 0; i < 4; i++)
        leo_io[LEO_SB_SD_LBA_3 + i] = lba >> (24 - 8*i);
    if (command == 2)
        for (unsigned i = 0; i < DEV_BSIZE; i++)
            SD(DATA) = data[i];
    SD(COMMAND) = command;
    for (unsigned n = 0; n < 2000000; n++) {
        uint8_t status = SD(STATUS);
        if (status & 1)
            continue;
        if (status != (command == 1 ? 26 : 10))
            return EIO;
        if (command == 1)
            for (unsigned i = 0; i < DEV_BSIZE; i++)
                data[i] = SD(DATA);
        return SD(STATUS) == 10 && SD(GENERATION) == generation ? 0 : EIO;
    }
    online = false;
    return EIO;
}

static int
sd_match(device_t parent, cfdata_t cf, void *aux)
{
    return 1;
}

static void
sd_attach(device_t parent, device_t self, void *aux)
{
    SD(RESET) = 1;
    SD(GRANT) = 3;
    generation = SD(GENERATION);
    online = SD(OWNER) == 3;
    if (!online)
        panic("SD root lock failed");
    aprint_normal(" root LBA %u, %u blocks\n", LEO_SD_ROOT, LEO_SD_ROOT_BLOCKS);
}

CFATTACH_DECL_NEW(leosd, 0, sd_match, sd_attach, NULL, NULL);

static int
sd_open(dev_t dev, int flags, int fmt, struct lwp *l)
{
    return online && minor(dev) == 0 ? 0 : ENXIO;
}

static void
sd_strategy(struct buf *bp)
{
    bp->b_resid = bp->b_bcount;
    if (minor(bp->b_dev) || bp->b_blkno < 0 || bp->b_blkno >= LEO_SD_ROOT_BLOCKS ||
        bp->b_bcount % DEV_BSIZE ||
        bp->b_bcount / DEV_BSIZE > LEO_SD_ROOT_BLOCKS - bp->b_blkno) {
        bp->b_error = EINVAL;
    } else {
        unsigned cmd = bp->b_flags & B_READ ? 1 : 2;
        unsigned lba = LEO_SD_ROOT + bp->b_blkno;
        uint8_t *data = bp->b_data;
        while (bp->b_resid) {
            int s = splbio();
            int error = transfer(cmd, lba++, data);
            /* The mounted block vnode cannot be reopened by a user
             * process. Complete each buffer write with a device fence. */
            if (!error && cmd == 2 && bp->b_resid == DEV_BSIZE)
                error = transfer(3, 0, NULL);
            splx(s);
            if (error) {
                bp->b_error = error;
                break;
            }
            bp->b_resid -= DEV_BSIZE;
            data += DEV_BSIZE;
        }
    }
    biodone(bp);
}

static int
sd_ioctl(dev_t dev, u_long cmd, void *data, int flag, struct lwp *l)
{
    if (cmd != DIOCCACHESYNC)
        return ENOTTY;
    int s = splbio();
    int error = transfer(3, 0, NULL);
    splx(s);
    return error;
}

const struct bdevsw leosd_bdevsw = {
    .d_open = sd_open, .d_close = nullclose, .d_strategy = sd_strategy,
    .d_ioctl = sd_ioctl, .d_dump = nodump, .d_psize = nosize,
    .d_discard = nodiscard, .d_flag = D_DISK
};
