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

#include "card.h"

/* Copy only bytes from the same stream we hash. Even non-loadable ELF
 * sections and final padding contribute to the digest. */
static word load_slot(unsigned slot, const struct record *r) {
    byte block[BLOCK];
    struct layout layout;
    struct sha256 hash;
    unsigned base = slot_lba(slot);
    if (!sector(base, block)) return 0;
    unsigned size = envelope(block, r->blocks);
    if (!size) return 0;
    sha_start(&hash);
    sha_sector(&hash, block);
    for (unsigned i = 1; i < r->blocks; i++) {
        if (!sector(base+i, block)) return 0;
        if (i == 1 && !decode_elf(&layout, block, size)) return 0;
        sha_sector(&hash, block);
        unsigned pos = (i-1)*BLOCK;
        if (pos+BLOCK > size && !zeros(block+(size-pos), pos+BLOCK-size)) return 0;
        for (unsigned j = 0; j < layout.used; j++) {
            struct segment *s = &layout.segments[j];
            unsigned start = pos > s->offset ? pos : s->offset;
            unsigned end = s->offset + s->filesz;
            if (end > pos+BLOCK) end = pos+BLOCK;
            for (unsigned k = start; k < end; k++)
                ((byte *)s->address)[k-s->offset] = block[k-pos];
        }
    }
    if (!sha_matches(&hash, r->blocks, r->digest)) return 0;
    for (unsigned j = 0; j < layout.used; j++) {
        struct segment *s = &layout.segments[j];
        for (unsigned k = s->filesz; k < s->memsz; k++) ((byte *)s->address)[k] = 0;
    }
    return layout.entry;
}

static word load(void) {
    byte block[BLOCK];
    struct layout layout;
    word entry;
    if (!sector(0, block)) goto io_error;
    if (provisioned(block)) {
        struct record records[2];
        for (unsigned i = 0; i < 2; i++) {
            records[i].generation = 0;
            if (sector(record_lba(i), block)) decode_record(&records[i], i, block);
        }
        unsigned first = records[1].generation > records[0].generation;
        for (unsigned n = 0; n < 2; n++) {
            unsigned i = first ^ n;
            if (records[i].generation && (entry = load_slot(i, &records[i]))) {
                print(i ? "slot B " : "slot A ");
                goto loaded;
            }
        }
        goto invalid;
    }
    /* Legacy v1 media are read-only and keep their original access order. */
    word size = be32(block + 8);
    if (be32(block) != 0x4c454f36 || be32(block+4) != 0x384b3031 ||
        size < 52 || size > LEO_DRAM_SIZE) goto invalid;
    if (!sector(1, block)) goto io_error;
    if (!decode_elf(&layout, block, size)) goto invalid;
    entry = layout.entry;
    unsigned used = layout.used;
    struct segment *segments = layout.segments;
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
loaded:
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

static void command(char *line, word *entry, byte *generation) {
    char *cmd = token(&line);
    if (!*cmd) return;
    char *a = token(&line), *b = token(&line);
    if (IO(SD_OWNER)) {
        *entry = 0;
        print("SD busy");
        return;
    }
    if (!*a && equal(cmd, "help")) {
        print("hex: dump addr count | write addr byte | memtest addr count (destructive)\r\n"
              "load | go | sd | help | flash (management only)");
    } else if (!*a && equal(cmd, "flash")) {
        if (IO(CONSOLE_STATUS) & SERVICE) upload();
        print("management only");
    } else if (!*a && equal(cmd, "sd")) {
        *entry = 0;
        if (!(IO(SD_STATUS) & 1)) {
            IO(SD_RESET) = 1;
            IO(SD_GRANT) = 1;
        }
        print(IO(SD_OWNER) == 1 ? "SD parked" : "SD busy");
    } else if (!*a && equal(cmd, "load")) {
        *generation = IO(SD_GENERATION);
        *entry = load();
        if (*generation != IO(SD_GENERATION)) *entry = 0;
    } else if (!*a && equal(cmd, "go")) {
        if (*entry && *generation == IO(SD_GENERATION)) {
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
    byte generation = 0;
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
            else command(line, &entry, &generation);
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
