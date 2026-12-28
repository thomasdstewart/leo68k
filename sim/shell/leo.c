/* SPDX-License-Identifier: GPL-2.0-or-later
 * Headless leo68k board adapter included by Hatari's newcpu.c. */
#include "leo68k_map.h"
#include <unistd.h>
#include <poll.h>

extern void reset_fixture(void), poll_bus(void), devices(void), sample(unsigned);
extern void usb(unsigned), media(unsigned), link_up(unsigned);
extern unsigned exchange(unsigned, unsigned), irq(void), receive_byte(unsigned, unsigned);
extern int transmit_byte(unsigned);
extern void mount_writer(int (*)(uint32_t, const uint8_t *));
extern unsigned flush_count(void);
extern void mount_image(int (*)(uint32_t, uint8_t *), const uint8_t *, uint16_t);

static unsigned char ram[LEO_DRAM_SIZE], rom[LEO_ROM_SIZE];
static int latch;
static bool launched;
static uint8_t low[65536], high[65536];
static unsigned fline_at_input;
static struct pollfd input = { .fd = STDIN_FILENO, .events = POLLIN };
static FILE *card;
static struct pollfd serial = { .fd = -1, .events = POLLIN };
static unsigned net_tx, net_rx;
static unsigned long long instructions;
static unsigned writes;
static unsigned ticks, iacks, user_ops, fline, faults, syscalls, reads, rx, timer_irqs;

static uint16_t crc16(const unsigned char *data, size_t len)
{
    uint16_t crc = 0;
    while (len--) {
        crc ^= *data++ << 8;
        for (int i = 0; i < 8; i++)
            crc = (crc << 1) ^ ((crc & 0x8000) ? 0x1021 : 0);
    }
    return crc;
}

static int sector(uint32_t lba, uint8_t *data)
{
    if (fseek(card, 512L*lba, SEEK_SET) || fread(data, 1, 512, card) != 512)
        return -1;
    reads++;
    return crc16(data, 512);
}

static int write_sector(uint32_t lba, const uint8_t *data)
{
    if (lba - LEO_SD_ROOT >= LEO_SD_ROOT_BLOCKS ||
        fseek(card, 512L*lba, SEEK_SET) || fwrite(data, 1, 512, card) != 512 || fflush(card))
        return -1;
    writes++;
    return 0;
}

static void fail_board(const char *why, unsigned addr)
{
    fprintf(stderr, "%s %08x pc=%08x sp=%08x vbr=%08x sr=%04x n=%llu\n",
        why, addr, m68k_getpc(), m68k_areg(regs,7), regs.vbr, regs.sr, instructions);
    exit(1);
}

static unsigned port_access(unsigned addr, int byte)
{
    if (!regs.s || addr - LEO_IO_BASE >= 0xc0)
        fail_board("invalid port", addr);
    unsigned word = (1u<<25) | (addr - LEO_IO_BASE) | (byte < 0 ? 1u<<24 : (unsigned)byte<<8);
    unsigned value = exchange(word, 1);
    int c;
    while ((c = transmit_byte(0)) >= 0)
        putchar(c);
    if (serial.fd >= 0) {
        while ((c = transmit_byte(1)) >= 0) {
            uint8_t byte_out = c;
            if (write(serial.fd, &byte_out, 1) != 1)
                fail_board("serial output", c);
            net_tx++;
        }
    }
    poll_bus();
    devices();
    return value;
}

static uint8_t *memory_at(unsigned a, unsigned size, bool write)
{
    if (a <= sizeof(ram)-size && (latch & 1))
        return ram+a;
    if (!write && !(latch & 1) && a <= sizeof(rom)-size)
        return rom+a;
    if (!write && a-LEO_ROM_BASE <= sizeof(rom)-size)
        return rom+(a-LEO_ROM_BASE);
    fail_board(write ? "invalid write" : "invalid read", a);
    return NULL;
}

static uae_u32 lb(uaecptr a)
{
    if (a >= LEO_IO_BASE && a <= LEO_IO_END)
        return port_access(a, -1);
    return *memory_at(a, 1, false);
}
static uae_u32 lw(uaecptr a) { return do_get_mem_word(memory_at(a, 2, false)); }
static uae_u32 ll(uaecptr a) { return do_get_mem_long(memory_at(a, 4, false)); }
static void sb(uaecptr a, uae_u32 v)
{
    if (a == LEO_LOCAL_BASE) {
        if (!regs.s || (v & 3) != (latch ? 3 : 1))
            fail_board("unexpected latch", v);
        latch = (latch & 1) | (v & 3);
    }
    else if (a >= LEO_IO_BASE && a <= LEO_IO_END)
        port_access(a, v & 255);
    else
        *memory_at(a, 1, true) = v;
}
static void sw(uaecptr a, uae_u32 v) { do_put_mem_word(memory_at(a, 2, true), v); }
static void sl(uaecptr a, uae_u32 v) { do_put_mem_long(memory_at(a, 4, true), v); }
static uae_u8 *translate_address(uaecptr a) { return memory_at(a, 1, false); }
static int valid_address_leo(uaecptr a, uae_u32 len) { return a < sizeof(ram) && len <= sizeof(ram)-a; }
static addrbank leo_bank = {
    .lget=ll, .wget=lw, .bget=lb, .lput=sl, .wput=sw, .bput=sb,
    .lgeti=ll, .wgeti=lw, .xlateaddr=translate_address, .check=valid_address_leo,
    .name="leo68k", .flags=ABFLAG_RAM
};

static void leo_exception(int nr)
{
    if (nr == 2) faults++;
    if (nr == 11 && !regs.s) fline++;
    if (nr == 32 && !regs.s) syscalls++;
}

/* The harness observes the handoff without changing CPU or memory state. */
static void handoff(void)
{
    if (!regs.s || regs.intmask != 7 || latch != 3 || regs.vbr ||
        m68k_areg(regs,0) != sizeof(low) || m68k_areg(regs,1) != LEO_IO_BASE ||
        m68k_dreg(regs,0) != sizeof(ram) || m68k_areg(regs,7) != sizeof(ram))
        fail_board("bad monitor handoff", regs.instruction_pc);
    memcpy(low, ram, sizeof(low));
    memcpy(high, ram + sizeof(ram) - sizeof(high), sizeof(high));
    launched = true;
}

static void stats(void)
{
    if (!launched || memcmp(low, ram, sizeof(low)) ||
        memcmp(high, ram + sizeof(ram) - sizeof(high), sizeof(high)))
        fail_board("monitor reservation changed", 0);
    if (serial.fd >= 0)
        fprintf(stderr, "network tx=%u rx=%u\n", net_tx, net_rx);
    fprintf(stderr, "instructions=%llu ms=%u iacks=%u timer=%u rx=%u "
            "user=%u fline=%u faults=%u syscalls=%u sectors=%u latch=%d new_fline=%u writes=%u flushes=%u\n",
            instructions, ticks, iacks, timer_irqs, rx, user_ops, fline,
            faults, syscalls, reads, latch, fline - fline_at_input, writes, flush_count());
}

static void step_board(void)
{
    if (!launched && regs.instruction_pc == sizeof(low))
        handoff();
    if (!regs.s) user_ops++;
    ++instructions;
    if (regs.halted)
        fail_board("halt", 0);
    /* Advance one model millisecond per 2048 instructions or idle step. */
    if ((instructions & 2047) && !regs.stopped)
        return;
    do {
        ++ticks;
        sample(3);
        /* Bound input bursts on the separate serial path. Let the host
         * PPP process run while the CPU is stopped between timer IRQs. */
        if (serial.fd >= 0 && user_ops && poll(&serial, 1, regs.stopped ? 1 : 0) > 0) {
            uint8_t ch;
            if (read(serial.fd, &ch, 1) != 1 || !receive_byte(1, ch))
                fail_board("network disconnected or RX overflow", net_rx);
            net_rx++;
            link_up(1);
        }
        if (user_ops && ticks % 8 == 0 && poll(&input, 1, 0) > 0) {
            unsigned char ch;
            int n = read(STDIN_FILENO, &ch, 1);
            /* In noncanonical terminal mode Ctrl-D arrives as a byte. */
            if (!n || (n == 1 && ch == 4 && isatty(STDIN_FILENO))) {
                stats();
                exit(0);
            }
            if (n > 0) {
                if (!receive_byte(0, ch))
                    fail_board("RX overflow", ch);
                if (!rx)
                    fline_at_input = fline;
                rx++;
            }
        }
        poll_bus();
        if (regs.intmask < 2 && irq()) {
            iacks++;
            if (irq() & LEO_SB_IRQ_TIMER)
                timer_irqs++;
            m68k_resumestopped();
            do_interrupt(2);
        }
    } while (regs.stopped);
}

int main(int argc, char **argv)
{
    bool writable = argc == 4 && !strcmp(argv[3], "--disposable");
    if (argc == 5 && !strcmp(argv[3], "--serial-fd")) {
        char *end;
        long fd = strtol(argv[4], &end, 10);
        if (*end || fd < 3 || fd > 0x7fffffff) return 2;
        serial.fd = fd;
    } else if (argc != 3 && !writable) return 2;
    setbuf(stdout,NULL);
    FILE *flash = fopen(argv[1],"rb");
    card = fopen(argv[2], writable ? "r+b" : "rb");
    if (!flash || !card || fread(rom,1,sizeof(rom),flash) != sizeof(rom))
        return 2;
    fclose(flash);
    reset_fixture();
    fseek(card,0,SEEK_END);
    unsigned size = (ftell(card)-1)/(512*1024);
    uint8_t csd[16] = {0x40, [7]=size>>16, [8]=size>>8, [9]=size};
    mount_image(sector,csd,crc16(csd,16));
    if (writable) mount_writer(write_sector);
    media(1);
    devices();
    usb(1);
    link_up(0);
    for (const char *p="load\rgo\r"; *p; p++)
        receive_byte(0,*p);
    poll_bus();
    for (unsigned i=0; i<MEMORY_BANKS; i++)
        mem_banks[i]=&leo_bank;
    changed_prefs.cpu_model=68030;
    changed_prefs.mmu_model=68030;
    changed_prefs.fpu_model=0;
    init_m68k();
    build_cpufunctbl();
    set_x_funcs();
    m68k_reset2(true);
    set_x_funcs();
    m68k_run_mmu030();
    return 1;
}
