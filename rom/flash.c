/* All instructions, literals, exception targets, image and stack must live in
 * DRAM from the first command to the final readback. No C library calls. */
#include "leo68k_map.h"
typedef unsigned char uint8_t;
typedef unsigned int uint32_t;
typedef __UINTPTR_TYPE__ uintptr_t;

#ifdef FLASH_TEST
#define RAM
extern uint8_t read_rom(uint32_t offset);
extern void write_rom(uint32_t offset, uint8_t data);
#else
#define RAM __attribute__((section(".ramtest.flash")))
#define read_rom(i) (*(volatile uint8_t *)(LEO_ROM_BASE + (i)))
#define write_rom(i, v) (read_rom(i) = (v))
#endif

enum { SECTOR = 4096 };

RAM uint32_t image_crc(const uint8_t *image) {
    uint32_t crc = 0xffffffffu;
    for (unsigned i = 0; i < LEO_ROM_SIZE; ++i) {
        crc ^= image[i];
        for (unsigned j = 0; j < 8; ++j)
            crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320u : 0);
    }
    return ~crc;
}

static RAM void unlock(uint8_t command) {
    write_rom(0x5555, 0xaa);
    write_rom(0x2aaa, 0x55);
    write_rom(0x5555, command);
}

static RAM int complete(unsigned offset, uint8_t value, unsigned limit) {
    // DQ7 data polling, then a fresh pair of stable reads (DQ6).
    while (limit--) {
        if (((read_rom(offset) ^ value) & 0x80) == 0 &&
            read_rom(offset) == value && read_rom(offset) == value) return 1;
    }
    return 0;
}

RAM int program_image(const uint8_t *image, uint32_t crc) {
    unlock(0x90);
    // Each read traverses the full local wait chain. Discard one for tIDA.
    (void)read_rom(0);
    int match = read_rom(0) == 0xbf && read_rom(1) == 0xb7;
    write_rom(0, 0xf0);
    (void)read_rom(0);
    if (!match) return 0;

    // Leave the vector sector until last. This is still single-bank flash.
    for (unsigned next = SECTOR; next <= LEO_ROM_SIZE; next += SECTOR) {
        unsigned start = next == LEO_ROM_SIZE ? 0 : next;
        unsigned end = start + SECTOR;
        unsigned i = start;
        while (i < end && read_rom(i) == image[i]) ++i;
        if (i == end) continue;
        unlock(0x80);
        write_rom(0x5555, 0xaa);
        write_rom(0x2aaa, 0x55);
        write_rom(start, 0x30);
        if (!complete(start, 0xff, 200000)) return 0;
        for (i = start; i < end; ++i)
            if (read_rom(i) != 0xff) return 0;
        for (i = start; i < end; ++i) {
            if (image[i] == 0xff) continue;
            unlock(0xa0);
            write_rom(i, image[i]);
            if (!complete(i, image[i], 256)) return 0;
        }
    }
    for (unsigned i = 0; i < LEO_ROM_SIZE; ++i)
        if (read_rom(i) != image[i]) return 0;
    return image_crc(image) == crc;
}

#ifndef FLASH_TEST
#define LATCH (*(volatile uint8_t *)LEO_LOCAL_BASE)
#define IO_REG(n) (*(volatile uint8_t *)(LEO_IO_BASE + LEO_SB_##n))

// Do not return through a potentially erased ROM stack frame.
static RAM __attribute__((noreturn)) void stopped(void) {
    for (;;) __asm__ volatile ("nop");
}

static RAM __attribute__((noreturn)) void fault(void) {
    LATCH = LEO_LATCH_ROM_OFF_MASK;
    stopped();
}

RAM __attribute__((noreturn)) void flash_run(const uint8_t *image, uint32_t crc) {
    __asm__ volatile ("move.w #0x2700,%%sr" ::: "memory");
    // VBR remains zero from cold start. Even a BERR must avoid ROM.
    for (unsigned i = 2; i < 256; ++i)
        *(volatile uintptr_t *)(4*i) = (uintptr_t)fault;
    if (image_crc(image) != crc) fault();
    LATCH = LEO_LATCH_ROM_OFF_MASK | LEO_LATCH_FLASH_ARM_MASK;
    int ok = program_image(image, crc);
    LATCH = LEO_LATCH_ROM_OFF_MASK | (ok ? LEO_LATCH_LED_MASK : 0);
    for (unsigned i = 0; i < 100000; ++i) {
        if ((IO_REG(CONSOLE_STATUS) & 0x16) == 0x16) {
            IO_REG(CONSOLE_DATA) = ok ? 'K' : 'E';
            break;
        }
    }
    stopped();
}
#endif
