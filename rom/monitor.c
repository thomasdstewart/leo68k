/* Freestanding, big-endian MC68030. The offline handler shares one byte of diagnostic scratch. */
#include "leo68k_map.h"

typedef unsigned char byte;
typedef unsigned long word;
_Static_assert(sizeof(word) == 4, "ELF32 needs 32-bit words");
#define IO(name) (*(volatile byte *)(LEO_IO_BASE + LEO_SB_##name))
#define BLOCK LEO_SB_BLOCK_BYTES
#define LIMIT (LEO_DRAM_END + 1 - 0x10000ul)
#define RX 1
#define SPACE 2
#define LINK 4
#define OVERRUN 8

extern void launch(word entry) __attribute__((noreturn));
extern void offline(void) __attribute__((noreturn));

/* Scratch lies in the protected low 64 KiB. No reads of the local latch. */
extern volatile byte scratch;

static void set_dark(byte dark) {
    if (scratch == dark) return;
    scratch = dark;
    *(volatile byte *)LEO_LOCAL_BASE = LEO_LATCH_ROM_OFF_MASK | (dark ? 0 : LEO_LATCH_LED_MASK);
}

static word milliseconds(void) {
    /* The high byte snapshots all four. Sequence the volatile reads. */
    word t = IO(TIMER_TICK_3);
    t = t << 8 | IO(TIMER_TICK_2);
    t = t << 8 | IO(TIMER_TICK_1);
    return t << 8 | IO(TIMER_TICK_0);
}

static void send(byte c) {
    for (;;) {
        byte status = IO(CONSOLE_STATUS);
        if ((status & (LINK | SPACE)) == (LINK | SPACE)) break;
        set_dark(0);  /* A stalled transmitter must not strand STATUS off. */
    }
    IO(CONSOLE_DATA) = c;
}

static void print(const char *s) {
    while (*s) send(*s++);
}

static void hex(word n, unsigned digits) {
    while (digits) send("0123456789ABCDEF"[n >> (4 * --digits) & 15]);
}

/* Exclude vectors and the old RAM diagnostic, and reserve 64 KiB at the top.
   Check by subtraction before forming any end address. */
static int safe(word start, word length) {
    return start >= 0x10000 && start < LIMIT && length && length <= LIMIT - start;
}

static int sector(word lba, byte *block) {
    enum { BUSY = 1, DONE = 2, ERROR = 4, DATA = 16 };
    if (IO(SD_STATUS) & BUSY) return 0;
    IO(SD_RESET) = 1;
    IO(SD_LBA_3) = lba >> 24;
    IO(SD_LBA_2) = lba >> 16;
    IO(SD_LBA_1) = lba >> 8;
    IO(SD_LBA_0) = lba;
    IO(SD_COMMAND) = 1;
    for (word polls = 0; polls < 2000000; ++polls) {
        byte status = IO(SD_STATUS);
        if (status & BUSY) continue;
        if ((status & (DONE | DATA | ERROR)) != (DONE | DATA)) return 0;
        for (unsigned i = 0; i < BLOCK; ++i) block[i] = IO(SD_DATA);
        return (IO(SD_STATUS) & (BUSY | DONE | ERROR | DATA)) == DONE;
    }
    return 0;
}

static word be32(const byte *p) {
    return (word)p[0] << 24 | (word)p[1] << 16 | (word)p[2] << 8 | p[3];
}

/* Only CDC 1 can enter service mode. On any failure consume no more input,
 * including late image bytes that might otherwise become monitor commands. */
#define SERVICE 16
extern unsigned image_crc(const byte *);
extern void flash_run(const byte *, unsigned) __attribute__((noreturn));

static void abort_upload(void) __attribute__((noreturn));
static void abort_upload(void) {
    if ((IO(CONSOLE_STATUS) & (LINK | SPACE)) == (LINK | SPACE))
        IO(CONSOLE_DATA) = 'E';
    for (;;) {}
}

static void receive(byte *p, word count) {
    word start = milliseconds();
    while (count) {
        byte status = IO(CONSOLE_STATUS);
        if ((status & (LINK | SERVICE | OVERRUN)) != (LINK | SERVICE)) abort_upload();
        if (status & RX) {
            *p++ = IO(CONSOLE_DATA);
            --count;
        } else if (milliseconds() - start >= 30000) abort_upload();
    }
}

static void upload(void) {
    byte header[12];
    byte *image = (byte *)0x10000;
    print("READY SF040 1\r\n");
    receive(header, sizeof header);
    if (be32(header) != 0x4c363801 || be32(header + 4) != LEO_ROM_SIZE) abort_upload();
    word crc = be32(header + 8);
    for (word pos = 0; pos < LEO_ROM_SIZE; pos += BLOCK) {
        send('+');
        receive(image + pos, BLOCK);
    }
    word pc = be32(image + 4);
    if (be32(image) != LEO_DRAM_END + 1 || pc < LEO_ROM_BASE + 8 ||
        pc > LEO_ROM_END || (pc & 1) || image_crc(image) != crc) abort_upload();
    print("COMMIT ");
    hex(crc, 8);
    print("\r\n");
    receive(header, 8);
    if (be32(header) != 0x4255524e || be32(header + 4) != crc) abort_upload();
    send('!');
    flash_run(image, crc);
}

struct segment {
    word offset, address, filesz, memsz;
};

/* LBA 0 is the envelope. All ELF metadata we trust fits in LBA 1.
   Keep validated descriptors separate from the reusable sector buffer. */
static word load(void) {
    byte block[BLOCK];
    struct segment segments[14];
    unsigned used = 0;
    int executable = 0;
    if (!sector(0, block)) goto io_error;
    word size = be32(block + 8);
    /* ASCII LEO68K01, then the unpadded file length. */
    if (be32(block) != 0x4c454f36 || be32(block+4) != 0x384b3031 ||
        size < 52 || size > LEO_DRAM_SIZE) goto invalid;
    if (!sector(1, block)) goto io_error;
    word entry = be32(block+24);
    unsigned count = (unsigned)block[44] << 8 | block[45];
    /* ELF32, big-endian, ET_EXEC, EM_68K, 52-byte header and 32-byte entries. */
    if (be32(block) != 0x7f454c46 || block[4] != 1 || block[5] != 2 ||
        block[6] != 1 || be32(block+16) != 0x00020004 || be32(block+20) != 1 ||
        be32(block+28) != 52 || be32(block+40) != 0x00340020 ||
        !count || count > 14 || 52 + 32 * count > size || (entry & 1)) goto invalid;

    for (unsigned i = 0; i < count; ++i) {
        byte *p = block + 52 + 32 * i;
        word type = be32(p);
        /* Skip PT_NULL, NOTE, PHDR and GNU_STACK. Only PT_LOAD supplies bytes. */
        if (type == 0 || type == 4 || type == 6 || type == 0x6474e551) continue;
        if (type != 1) goto invalid;
        struct segment *s = &segments[used];
        s->offset = be32(p+4);
        s->address = be32(p+8);
        s->filesz = be32(p+16);
        s->memsz = be32(p+20);
        word flags = be32(p+24), align = be32(p+28);
        if (s->address != be32(p+12) || !safe(s->address, s->memsz) ||
            s->offset > size || s->filesz > size - s->offset ||
            s->filesz > s->memsz || (flags & ~7ul) ||
            (align > 1 && ((align & (align - 1)) ||
                           ((s->offset ^ s->address) & (align - 1))))) goto invalid;
        for (unsigned j = 0; j < used; ++j) {
            struct segment *t = &segments[j];
            if (s->address < t->address + t->memsz && t->address < s->address + s->memsz)
                goto invalid;
        }
        if ((flags & 1) && entry >= s->address && s->filesz >= 2 &&
            entry - s->address <= s->filesz - 2) executable = 1;
        ++used;
    }
    if (!executable) goto invalid;

    for (unsigned i = 0; i < used; ++i) {
        struct segment *s = &segments[i];
        byte *dest = (byte *)s->address;
        for (word j = 0; j < s->filesz;) {
            word offset = s->offset + j;
            if (!sector(1 + offset / BLOCK, block)) goto io_error;
            unsigned pos = offset % BLOCK;
            while (pos < BLOCK && j < s->filesz) dest[j++] = block[pos++];
        }
        for (word j = s->filesz; j < s->memsz; ++j) dest[j] = 0;
    }
    print("entry ");
    hex(entry, 8);
    return entry;
invalid:
    print("invalid image");
    return 0;
io_error:
    print("SD error");
    return 0;
}

static int equal(const char *a, const char *b) {
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}

static char *token(char **line) {
    char *p = *line;
    while (*p == ' ') ++p;
    char *start = p;
    while (*p && *p != ' ') ++p;
    if (*p) *p++ = 0;
    *line = p;
    return start;
}

static int number(const char *s, word *result) {
    if (!*s) return 0;
    word value = 0;
    for (unsigned i = 0; *s; ++i) {
        char c = *s++;
        if (i == 8) return 0;
        if (c >= '0' && c <= '9') value = value * 16 + c - '0';
        else if (c >= 'a' && c <= 'f') value = value * 16 + c - 'a' + 10;
        else if (c >= 'A' && c <= 'F') value = value * 16 + c - 'A' + 10;
        else return 0;
    }
    *result = value;
    return 1;
}

static void command(char *line, word *entry) {
    char *cmd = token(&line);
    if (!*cmd) return;
    char *a = token(&line), *b = token(&line);
    if (!*a && equal(cmd, "help")) {
        print("hex: dump addr count | write addr byte | memtest addr count (destructive)\r\n"
              "load | go | help | flash (management only)");
    } else if (!*a && equal(cmd, "flash")) {
        if (IO(CONSOLE_STATUS) & SERVICE) upload();
        print("management only");
    } else if (!*a && equal(cmd, "load")) {
        *entry = load();
    } else if (!*a && equal(cmd, "go")) {
        if (*entry) {
            IO(TIMER_CONTROL) = 0;
            IO(TIMER_STATUS) = 3;  /* Clear expired and missed before handoff. */
            launch(*entry);
        }
        print("load first");
    } else {
        word address, arg;
        int write = equal(cmd, "write"), dump = equal(cmd, "dump");
        if ((!write && !dump && !equal(cmd, "memtest")) || !number(a, &address) ||
            !number(b, &arg) || *token(&line)) {
            print("syntax");
            return;
        }
        if (!safe(address, write ? 1 : arg) || (write && arg > 255) || (dump && arg > 256)) {
            print("range");
            return;
        }
        volatile byte *p = (volatile byte *)address;
        if (dump) {
            for (word i = 0; i < arg; ++i) {
                if (!(i % 16)) {
                    if (i) print("\r\n");
                    hex(address + i, 8);
                }
                send(' ');
                hex(p[i], 2);
            }
            return;
        }
        *entry = 0;  /* Require a fresh validated load after any memory change. */
        if (write) {
            *p = arg;
            print(*p == arg ? "OK" : "verify failed");
            return;
        }
        for (unsigned mask = 0x55; mask <= 0xaa; mask += 0x55) {
            for (word i = 0; i < arg; ++i) p[i] = i ^ mask;
            for (word i = 0; i < arg; ++i) {
                if (p[i] != (byte)(i ^ mask)) {
                    print("fail ");
                    hex(address + i, 8);
                    return;
                }
            }
        }
        print("OK");
    }
}

void monitor(void) {
    if (IO(ID) != LEO_SB_ID_RESET_VALUE || IO(ABI) != LEO_SB_ABI_RESET_VALUE)
        offline();
    IO(IRQ_MASK) = 0;
    word entry = 0;
    char line[80];
    unsigned n = 0;
    int discard = 0, after_cr = 0;
    while (!(IO(CONSOLE_STATUS) & LINK)) {}
    IO(TIMER_CONTROL) = 0;
    IO(TIMER_DIV_HI) = 0;
    IO(TIMER_DIV_LO) = 1;
    IO(TIMER_CONTROL) = 3;  /* periodic, one tick per millisecond, IRQ masked */
    print("leo68k\r\n> ");
    word start = milliseconds();
    int linked = 1;
    for (;;) {
        byte status = IO(CONSOLE_STATUS);
        if (!(status & LINK)) {
            set_dark(0);
            linked = 0;
            continue;
        }
        word now = milliseconds();
        if (!linked) start = now;
        linked = 1;
        word elapsed = now - start;  /* unsigned subtraction spans tick wrap */
        if (elapsed >= 1000) {
            start += 1000;
            if (elapsed >= 2000) start = now;  /* skip missed periods */
        }
        set_dark(now - start >= 900);
        if (status & OVERRUN) {
            IO(CONSOLE_CLEAR) = 1;
            discard = 1;
        }
        if (!(status & RX)) continue;
        byte c = IO(CONSOLE_DATA);
        if (c == '\n' && after_cr) { after_cr = 0; continue; }
        after_cr = c == '\r';
        if (after_cr || c == '\n') {
            set_dark(0);
            print("\r\n");
            line[n] = 0;
            if (discard) print("bad line");
            else command(line, &entry);
            n = discard = 0;
            print("\r\n> ");
            start = milliseconds();
        } else if (!discard) {
            if (c == 8 || c == 127) {
                if (n) { --n; print("\b \b"); }
            } else if (c < 32 || c > 126 || n == sizeof line - 1) {
                discard = 1;
            } else {
                line[n++] = c;
                send(c);
            }
        }
    }
}
