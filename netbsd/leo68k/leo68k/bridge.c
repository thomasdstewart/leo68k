/* RP2354B ABI 1. Only supervisor byte accesses through the CI mapping. */
#include <sys/param.h>
#include <sys/systm.h>
#include <sys/fcntl.h>
#include <sys/kernel.h>
#include <sys/conf.h>
#include <sys/cpu.h>
#include <sys/intr.h>
#include <sys/kauth.h>
#include <sys/tty.h>
#include <sys/timetc.h>
#include <dev/cons.h>
#include <machine/leo68k_map.h>

extern volatile uint8_t *leo_io;
static struct tty *port;
static void *rx_soft;
static bool polling;
void leo_bridge_attach(void);

#define RX_READY 1
#define TX_READY 2
#define LINK 4
#define RUN_PERIODIC 3
#define TIMER_CLEAR 3

static void
putbyte(dev_t dev, int ch)
{
    uint8_t status;
    do {
        status = leo_io[LEO_SB_CONSOLE_STATUS];
        if (!(status & LINK))
            return;
    } while (!(status & TX_READY));
    leo_io[LEO_SB_CONSOLE_DATA] = ch;
}

static int
getbyte(dev_t dev)
{
    while (!(leo_io[LEO_SB_CONSOLE_STATUS] & RX_READY))
        continue;
    return leo_io[LEO_SB_CONSOLE_DATA];
}

static void
poll_console(dev_t dev, int on)
{
    polling = on;
    leo_io[LEO_SB_CONSOLE_CONTROL] = !on && port && (port->t_state & TS_ISOPEN);
}

static struct consdev console = {
    .cn_getc = getbyte, .cn_putc = putbyte, .cn_pollc = poll_console,
    .cn_pri = CN_NORMAL, .cn_dev = NODEV
};

void
consinit(void)
{
    leo_io[LEO_SB_IRQ_MASK] = 0;
    leo_io[LEO_SB_TIMER_CONTROL] = 0;
    leo_io[LEO_SB_CONSOLE_CONTROL] = 0;
    cn_set_tab(&console);
}

static int
params(struct tty *tp, struct termios *t)
{
    ttylock(tp);
    tp->t_ispeed = t->c_ispeed;
    tp->t_ospeed = t->c_ospeed;
    tp->t_cflag = t->c_cflag;
    ttyunlock(tp);
    return 0;
}

static void
start_tx(struct tty *tp)
{
    if (tp->t_state & (TS_BUSY | TS_TIMEOUT | TS_TTSTOP))
        return;
    while (ttypull(tp) && (leo_io[LEO_SB_CONSOLE_STATUS] & TX_READY))
        leo_io[LEO_SB_CONSOLE_DATA] = getc(&tp->t_outq);
    if (ttypull(tp)) {
        tp->t_state |= TS_TIMEOUT;
        callout_schedule(&tp->t_rstrt_ch, 1);
    }
}

static int
port_open(dev_t dev, int flag, int mode, struct lwp *l)
{
    struct tty *tp = port;
    if (minor(dev) || !tp)
        return ENXIO;
    if (kauth_authorize_device_tty(l->l_cred, KAUTH_DEVICE_TTY_OPEN, tp))
        return EBUSY;
    ttylock(tp);
    if (!(tp->t_state & TS_ISOPEN) && !tp->t_wopen) {
        ttychars(tp);
        tp->t_iflag = TTYDEF_IFLAG;
        tp->t_oflag = TTYDEF_OFLAG;
        tp->t_lflag = TTYDEF_LFLAG;
        tp->t_cflag = TTYDEF_CFLAG;
        tp->t_ispeed = tp->t_ospeed = TTYDEF_SPEED;
        ttsetwater(tp);
    }
    tp->t_state |= TS_CARR_ON;
    ttyunlock(tp);
    int error = ttyopen(tp, 0, flag & O_NONBLOCK);
    if (!error) {
        error = tp->t_linesw->l_open(dev, tp);
        if (error)
            ttyclose(tp);
        else
            leo_io[LEO_SB_CONSOLE_CONTROL] = 1;
    }
    return error;
}

static int
port_close(dev_t dev, int flag, int mode, struct lwp *l)
{
    leo_io[LEO_SB_CONSOLE_CONTROL] = 0;
    port->t_linesw->l_close(port, flag);
    ttyclose(port);
    return 0;
}

static int
port_read(dev_t dev, struct uio *uio, int flag)
{
    return port->t_linesw->l_read(port, uio, flag);
}

static int
port_write(dev_t dev, struct uio *uio, int flag)
{
    return port->t_linesw->l_write(port, uio, flag);
}

static int
port_poll(dev_t dev, int events, struct lwp *l)
{
    return port->t_linesw->l_poll(port, events, l);
}

static struct tty *
port_tty(dev_t dev)
{
    return minor(dev) == 0 ? port : NULL;
}

static int
port_ioctl(dev_t dev, u_long cmd, void *data, int flag, struct lwp *l)
{
    int error = port->t_linesw->l_ioctl(port, cmd, data, flag, l);
    return error == EPASSTHROUGH ? ttioctl(port, cmd, data, flag, l) : error;
}

const struct cdevsw leotty_cdevsw = {
    .d_open = port_open, .d_close = port_close,
    .d_read = port_read, .d_write = port_write,
    .d_ioctl = port_ioctl, .d_poll = port_poll, .d_tty = port_tty,
    .d_stop = nostop, .d_mmap = nommap, .d_kqfilter = ttykqfilter,
    .d_discard = nodiscard, .d_flag = D_TTY,
};

static void
receive(void *arg)
{
    ttylock(port);
    if (!polling && (port->t_state & TS_ISOPEN)) {
        for (unsigned i = 0; i < 64 && (leo_io[LEO_SB_CONSOLE_STATUS] & RX_READY); i++)
            port->t_linesw->l_rint(leo_io[LEO_SB_CONSOLE_DATA], port);
        leo_io[LEO_SB_CONSOLE_CLEAR] = 1;
        leo_io[LEO_SB_CONSOLE_CONTROL] = 1;
    }
    ttyunlock(port);
}

/* Reading the high byte latches a snapshot. Exclude nested reads. */
static unsigned
timer_count(struct timecounter *tc)
{
    int s = splhigh();
    unsigned value = 0;
    for (unsigned i = 0; i < 4; i++)
        value = (value << 8) | leo_io[LEO_SB_TIMER_TICK_3+i];
    splx(s);
    return value;
}

static struct timecounter timer = {
    .tc_get_timecount = timer_count, .tc_counter_mask = 0xffffffff,
    .tc_frequency = 100, .tc_name = "rp2354b", .tc_quality = 100
};

/* Count expiries, including those coalesced behind a masked IPL2. */
static unsigned last_tick;

static int
bridge_intr(void *frame)
{
    uint8_t active = leo_io[LEO_SB_IRQ_ACTIVE];
    if (active & LEO_SB_IRQ_TIMER) {
        leo_io[LEO_SB_TIMER_STATUS] = TIMER_CLEAR;
        unsigned now = timer_count(&timer);
        while (last_tick != now) {
            last_tick++;
            hardclock(frame);
        }
    }
    if (active & LEO_SB_IRQ_CONSOLE) {
        leo_io[LEO_SB_CONSOLE_CONTROL] = 0;
        softint_schedule(rx_soft);
    }
    return 1;
}

void
leo_bridge_attach(void)
{
    port = tty_alloc();
    port->t_oproc = start_tx;
    port->t_param = params;
    port->t_dev = console.cn_dev = makedev(cdevsw_lookup_major(&leotty_cdevsw), 0);
    tty_attach(port);
    rx_soft = softint_establish(SOFTINT_SERIAL, receive, NULL);
    if (!rx_soft || !m68k_intr_establish(bridge_intr, NULL, NULL, 0,
            LEO_SB_IRQ_LEVEL, ISRPRI_TTY, 0))
        panic("bridge interrupt");
}

void
cpu_initclocks(void)
{
    if (hz != 100)
        panic("expected 100 Hz");
    stathz = 0;
    leo_io[LEO_SB_TIMER_DIV_HI] = 0;
    leo_io[LEO_SB_TIMER_DIV_LO] = 1000 / hz;
    leo_io[LEO_SB_TIMER_STATUS] = TIMER_CLEAR;
    leo_io[LEO_SB_IRQ_MASK] = LEO_SB_IRQ_CONSOLE | LEO_SB_IRQ_TIMER;
    last_tick = timer_count(&timer);
    leo_io[LEO_SB_TIMER_CONTROL] = RUN_PERIODIC;
    tc_init(&timer);
}

void
delay(unsigned int us)
{
    /* Conservative lower bound with caches disabled and <=25 MHz. */
    while (us--)
        __asm volatile(".rept 25; nop; .endr" ::: "memory");
}
