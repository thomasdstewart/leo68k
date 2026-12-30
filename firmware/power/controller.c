/* Standalone NUCLEO-F401RE, reset HSI 16 MHz, no runtime or interrupts.
 * For the retired external supply. See hardware/pd-wiring.csv and
 * https://github.com/thomasdstewart/leo68k/blob/a6ab2b5/docs/usb-power.md
 * before connecting. */
#include "policy.h"

#define REG(addr) (*(volatile uint32_t *)(addr))
#define A 0x40020000u
#define B (A + 0x400u)
#define C (B + 0x400u)
#define ADC 0x40012000u
#define COUNT REG(0xe0001004u)
#define SCL (1u << 8)
#define SDA (1u << 9)
#define INPUT REG(B + 16)
#define BSRR REG(B + 24)
#define DOG REG(0x40003000u)

static void delay(unsigned clocks)
{
    uint32_t start = COUNT;
    while ((uint32_t)(COUNT - start) < clocks) {}
}

/* Slow open drain master. A stretch, NACK or invalid length is a veto.
 * Split register pair over consecutive ticks to bound each transaction. */
static bool transfer(unsigned *byte, bool reading, bool last)
{
    unsigned v = *byte;
    for (unsigned bit = 128; bit; bit >>= 1) {
        BSRR = reading || (v & bit) ? SDA : SDA << 16;
        delay(42);
        BSRR = SCL;
        delay(42);
        if (!(INPUT & SCL)) return false;
        if (reading && (INPUT & SDA)) v |= bit;
        BSRR = SCL << 16;
    }
    BSRR = !reading || last ? SDA : SDA << 16;
    delay(42);
    BSRR = SCL;
    delay(42);
    bool ok = (INPUT & SCL) && (reading || !(INPUT & SDA));
    BSRR = SCL << 16;
    *byte = v;
    return ok;
}

static bool start(unsigned address)
{
    BSRR = SDA;
    delay(48);
    BSRR = SCL;
    delay(48);
    if ((INPUT & (SDA|SCL)) != (SDA|SCL)) return false;
    BSRR = SDA << 16;
    delay(48);
    BSRR = SCL << 16;
    return transfer(&address, false, false);
}

static uint32_t read_contract(unsigned reg, unsigned size)
{
    unsigned count = 0;
    bool ok = start(0x40) && transfer(&reg, false, false) && start(0x41)
              && transfer(&count, true, false) && count == size;
    uint32_t data = 0;
    for (unsigned i = 0; ok && i < size; i++) {
        unsigned byte = 0;
        ok = transfer(&byte, true, i == size-1);
        if (i < 4) data |= byte << (8*i);
    }
    BSRR = SDA << 16;
    delay(48);
    BSRR = SCL;
    delay(48);
    BSRR = SDA;
    return ok ? data : 0;
}

static unsigned sense(unsigned channel)
{
    REG(ADC + 0x34) = 10 + channel; /* PC0..5 */
    REG(ADC + 8) |= 1u << 30;
    while (!(REG(ADC) & 2)) {}
    unsigned raw = REG(ADC + 0x4c);
    /* 70k/10k and 10k/10k, 3.300 V reference. */
    return (raw * (channel < 2 ? 26400 : 6600) + 2047) / 4095;
}

static void stop(void)
{
    REG(A + 24) = 0xffu << 16;
    for (;;) {}
}

static void reset(void)
{
    REG(0xe000edfc) |= 1u << 24;
    REG(0xe0001000) |= 1;
    REG(0x40023830) |= 7;
    REG(0x40023844) |= 1u << 8;
    REG(A) = (REG(A) & 0xffff0000) | 0x5555;
    BSRR = SCL | SDA;
    REG(B+4) |= SCL | SDA;
    REG(B) = (REG(B) & ~0xf0000u) | 0x50000;
    REG(C) |= 0xfff;
    REG(ADC + 0x0c) = 0x24924; /* 84 ADC cycles, channels 10..15 */
    REG(ADC + 8) = 1;
    delay(1600);
    DOG = 0x5555;
    REG(0x40003008u) = 80;
    DOG = 0xcccc;
    struct control c = {0};
    uint32_t pdo = 0, rdo = 0;
    for (unsigned cycle = 0;; cycle++) {
        uint32_t begin = COUNT;
        if (cycle & 1) rdo = read_contract(0x35, 4);
        else pdo = read_contract(0x34, 6);
        unsigned flags = INPUT;
        struct sample s = {
            sense(0), sense(1), sense(2), sense(3), sense(4), sense(5),
            contract_ok(pdo, rdo), flags & (1u<<12), flags & (1u<<13), flags & (1u<<14)
        };
        /* Hardware holds reset after a brief veto even if the rails
           have recovered before this poll. Start ordered shutdown. */
        if (c.phase == RUN && !(flags & (1u<<15))) s.contract = false;
        unsigned out = tick(&c, s) | ((cycle & 1) << 7);
        if ((uint32_t)(COUNT - begin) >= 16000) stop();
        REG(A + 24) = ((out ^ 255u) << 16) | out;
        DOG = 0xaaaa;
        while ((uint32_t)(COUNT - begin) < 16000) {}
    }
}

__attribute__((section(".vectors"),used))
const uintptr_t vectors[] = {0x20018000, (uintptr_t)reset, (uintptr_t)stop, (uintptr_t)stop};
