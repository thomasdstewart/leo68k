/* Shared on-card validation for the freestanding monitor and the RP2354B.
 * All multi-byte fields are big-endian. No unaligned word accesses. */
#ifndef LEO_CARD_H
#define LEO_CARD_H
#include "leo68k_map.h"

typedef unsigned char octet;
typedef unsigned int u32;
_Static_assert(sizeof(u32) == 4 && LEO_SB_BLOCK_BYTES == 512, "SD format");
_Static_assert(LEO_SD_SLOT_A + LEO_SD_SLOT_BLOCKS <= LEO_SD_SLOT_B &&
               LEO_SD_SLOT_B + LEO_SD_SLOT_BLOCKS <= LEO_SD_ROOT, "slot overlap");

static inline u32 get32(const octet *p) {
    return (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3];
}

static inline void put32(octet *p, u32 x) {
    for (unsigned i = 4; i; x >>= 8) p[--i] = x;
}

static inline unsigned same_bytes(const octet *a, const octet *b, unsigned n) {
    while (n--) if (*a++ != *b++) return 0;
    return 1;
}

static inline unsigned zeros(const octet *p, unsigned n) {
    while (n--) if (*p++) return 0;
    return 1;
}

static inline u32 check_crc(const octet *p, unsigned n) {
    u32 crc = ~0u;
    while (n--) {
        crc ^= *p++;
        for (int i = 0; i < 8; i++)
            crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320u : 0);
    }
    return ~crc;
}

/* FIPS 180-4 sections 4.1.2, 4.2.2, 5 and 6.2. Input is always an
 * integral number of sectors, at most 32 MiB plus one envelope. */
struct sha256 { u32 h[8]; };
static inline u32 ror32(u32 x, int n) { return x >> n | x << (32-n); }

static inline void sha_block(struct sha256 *s, const octet *p) {
    static const u32 k[64] = {
        0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
        0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
        0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
        0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
        0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
        0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
        0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
        0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2
    };
    u32 w[64];
    for (int i=0; i<16; i++) w[i] = get32(p+4*i);
    for (int i=16; i<64; i++) {
        u32 x=w[i-15], y=w[i-2];
        w[i] = w[i-16] + (ror32(x,7)^ror32(x,18)^(x>>3))
             + w[i-7] + (ror32(y,17)^ror32(y,19)^(y>>10));
    }
    u32 a=s->h[0], b=s->h[1], c=s->h[2], d=s->h[3];
    u32 e=s->h[4], f=s->h[5], g=s->h[6], h=s->h[7];
    for (int i=0; i<64; i++) {
        u32 t=h+(ror32(e,6)^ror32(e,11)^ror32(e,25))+((e&f)^(~e&g))+k[i]+w[i];
        u32 u=(ror32(a,2)^ror32(a,13)^ror32(a,22))+((a&b)^(a&c)^(b&c));
        h=g; g=f; f=e; e=d+t; d=c; c=b; b=a; a=t+u;
    }
    s->h[0]+=a; s->h[1]+=b; s->h[2]+=c; s->h[3]+=d;
    s->h[4]+=e; s->h[5]+=f; s->h[6]+=g; s->h[7]+=h;
}

static inline void sha_start(struct sha256 *s) {
    static const u32 iv[8] = {0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,
                              0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    for (int i=0; i<8; i++) s->h[i]=iv[i];
}

static inline void sha_sector(struct sha256 *s, const octet *p) {
    for (unsigned i=0; i<512; i+=64) sha_block(s,p+i);
}

static inline int sha_matches(struct sha256 *s, unsigned blocks, const octet *expected) {
    octet pad[64];
    pad[0] = 0x80;
    for (unsigned i=1; i<60; i++) pad[i]=0;
    put32(pad+60, blocks*4096);
    sha_block(s,pad);
    for (int i=0; i<8; i++)
        if (s->h[i] != get32(expected+4*i)) return 0;
    return 1;
}

static int provisioned(const octet *p) {
    return get32(p)==0x4c454f36 && get32(p+4)==0x384b3032 &&
           get32(p+8)==LEO_SD_ROOT && get32(p+12)==LEO_SD_ROOT_BLOCKS &&
           zeros(p+16,492) && get32(p+508)==check_crc(p,508);
}

struct record {
    u32 generation, blocks;
    octet digest[32];
};

static inline unsigned slot_lba(unsigned i) { return i ? LEO_SD_SLOT_B : LEO_SD_SLOT_A; }
static inline unsigned record_lba(unsigned i) { return i ? LEO_SD_RECORD_B : LEO_SD_RECORD_A; }

static inline int decode_record(struct record *r, unsigned slot, const octet *p) {
    r->generation = 0;
    if (get32(p)!=0x4c534432 || get32(p+4)!=slot || !get32(p+8) ||
        get32(p+12)<2 || get32(p+12)>LEO_SD_SLOT_BLOCKS || !zeros(p+48,460) ||
        get32(p+508)!=check_crc(p,508)) return 0;
    r->generation=get32(p+8);
    r->blocks=get32(p+12);
    for (int i=0; i<32; i++) r->digest[i]=p[16+i];
    return 1;
}

static inline unsigned envelope(const octet *p, unsigned blocks) {
    u32 size = get32(p+8);
    return get32(p)==0x4c454f36 && get32(p+4)==0x384b3031 && zeros(p+12,500) &&
           size>=52 && size<=LEO_DRAM_SIZE && 1+(size+511)/512==blocks ? size : 0;
}

struct segment { u32 offset, address, filesz, memsz; };
struct layout { struct segment segments[14]; unsigned used; u32 entry; };

static inline int decode_elf(struct layout *layout, const octet *block, u32 size) {
    struct segment *segments=layout->segments;
    unsigned used=0, executable=0;
    u32 entry = get32(block+24);
    unsigned count = (unsigned)block[44] << 8 | block[45];
    /* ELF32, big-endian, ET_EXEC, EM_68K, 52-byte header and 32-byte entries. */
    if (get32(block) != 0x7f454c46 || block[4] != 1 || block[5] != 2 ||
        block[6] != 1 || get32(block+16) != 0x00020004 || get32(block+20) != 1 ||
        get32(block+28) != 52 || get32(block+40) != 0x00340020 ||
        !count || count > 14 || 52 + 32 * count > size || (entry & 1)) return 0;

    for (unsigned i = 0; i < count; ++i) {
        const octet *p = block + 52 + 32 * i;
        u32 type = get32(p);
        /* Skip PT_NULL, NOTE, PHDR and GNU_STACK. Only PT_LOAD supplies bytes. */
        if (type == 0 || type == 4 || type == 6 || type == 0x6474e551) continue;
        if (type != 1) return 0;
        struct segment *s = &segments[used];
        s->offset = get32(p+4);
        s->address = get32(p+8);
        s->filesz = get32(p+16);
        s->memsz = get32(p+20);
        u32 flags = get32(p+24), align = get32(p+28);
        if (s->address != get32(p+12) || s->address < 65536 || !s->memsz ||
            s->address >= LEO_DRAM_SIZE-65536 ||
            s->memsz > LEO_DRAM_SIZE-65536-s->address ||
            s->offset > size || s->filesz > size - s->offset ||
            s->filesz > s->memsz || (flags & ~7ul) ||
            (align > 1 && ((align & (align - 1)) ||
                           ((s->offset ^ s->address) & (align - 1))))) return 0;
        for (unsigned j = 0; j < used; ++j) {
            struct segment *t = &segments[j];
            if (s->address < t->address + t->memsz && t->address < s->address + s->memsz)
                return 0;
        }
        if ((flags & 1) && entry >= s->address && s->filesz >= 2 &&
            entry - s->address <= s->filesz - 2) executable = 1;
        ++used;
    }
    layout->used=used;
    layout->entry=entry;
    return executable;
}
#endif
