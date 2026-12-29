/* LEO-PD-01, sampled at 1 kHz from the independent power controller.
 * PPHV and clock loss also clamp MR# directly. A blocked bank must
 * discharge to cold before another attempt. Voltages in millivolts. */
#include <stdbool.h>
#include <stdint.h>

enum state { COLD, CHARGE, CONNECT, PLATEAU, OSC, WAIT_CLK, BOOST,
             LOAD, HOLD, RUN, RESET, DRAIN_IO, LOWER, DRAIN_AUX, LOCK };
enum outputs { PRE=1, BYPASS=2, VCC=4, AUX=8, HIGH=16, IO=32, RELEASE=64 };
struct sample {
    unsigned pd, bank, vcc, aux, io, dvdd;
    bool contract, protection_ok, clock, isolated;
};
struct control { enum state phase; unsigned elapsed; };

static bool contract_ok(uint32_t pdo, uint32_t rdo)
{
    /* Fixed 20 V, 4 A operating and maximum. Reject GiveBack, mismatch,
       invalid object positions and reserved bits. TPS25730 TRM pp.15-16. */
    return !(pdo >> 30) && ((pdo >> 10) & 1023) == 400 &&
           (pdo & 1023) >= 400 && (pdo & 1023) <= 500 &&
           (rdo >> 28) >= 1 && (rdo >> 28) <= 7 && !(rdo & 0x0c700000) &&
           ((rdo >> 10) & 1023) == 400 && (rdo & 1023) == 400;
}

static unsigned tick(struct control *c, struct sample s)
{
    const bool permit = s.protection_ok && s.contract && s.pd >= 18000 && s.pd <= 21000;
    const bool cold = s.vcc < 200 && s.io < 200 && s.aux < 200 && s.dvdd < 800;
    const bool plateau = s.vcc >= 3920 && s.vcc <= 4080;
    const bool full = s.vcc >= 5050 && s.vcc <= 5220;
    const bool aux = s.aux >= 3170 && s.aux <= 3420;
    const bool ready = s.io >= 3290 && s.io <= 3430;
    enum state p = c->phase, next = p;
    unsigned t = ++c->elapsed;

    if ((!s.protection_ok && p != COLD) || s.bank > 21200 || s.vcc > 5220 ||
        s.aux > 3420 || s.io > 3430 || (p >= PLATEAU && s.bank < 10000)) {
        next = LOCK;
    } else if (p >= CHARGE && p <= RUN &&
               (!permit || (p >= PLATEAU && s.bank < 16500) ||
                (p < LOAD && s.io >= 200) || (p < OSC && s.aux >= 200) ||
                (p <= WAIT_CLK && s.vcc > 4080) ||
                ((p == OSC || p == WAIT_CLK) && !plateau) ||
                (p >= WAIT_CLK && !aux) || (p >= BOOST && !s.clock) ||
                (p == BOOST && s.vcc < 3920) || (p >= LOAD && !full) ||
                (p >= HOLD && !ready))) {
        next = p >= LOAD ? RESET : p == BOOST ? LOWER : p >= OSC ? DRAIN_AUX : LOCK;
    } else switch (p) {
    case COLD:
        if (!cold || s.bank >= 1000) next = LOCK;
        else if (!permit) c->elapsed = 0;
        else if (t >= 100) next = CHARGE;
        break;
    case CHARGE:
        if (!cold || t >= 15000) next = LOCK;
        else if (s.bank >= 17000 && s.bank + 650 >= s.pd && t >= 1000) next = CONNECT;
        break;
    case CONNECT:
        if (!cold || s.bank < 17000) next = LOCK;
        else if (t >= 25) next = PLATEAU;
        break;
    case PLATEAU:
        if (plateau && t >= 210) next = OSC;
        else if (t >= 250) next = LOCK;
        break;
    case OSC:
        if (aux) next = WAIT_CLK;
        else if (t >= 30) next = DRAIN_AUX;
        break;
    case WAIT_CLK:
        if (t >= 8 && !s.clock) next = DRAIN_AUX;
        else if (t >= 14) next = BOOST;
        break;
    case BOOST:
        if (full && s.isolated && t >= 110) next = LOAD;
        else if (t >= 200) next = LOWER;
        break;
    case LOAD:
        if (!s.isolated || t >= 35) next = RESET;
        else if (ready) next = HOLD;
        break;
    case HOLD:
        if (!s.isolated) next = RESET;
        else if (t >= 2) next = RUN;
        break;
    case RUN: break;
    case RESET:
        if (s.isolated && t >= 2) next = DRAIN_IO;
        else if (t >= 5) next = LOCK;
        break;
    case DRAIN_IO:
        if (s.io < 200 && s.dvdd < 800) next = LOWER;
        else if (t >= 22) next = LOCK;
        break;
    case LOWER:
        if (plateau) next = DRAIN_AUX;
        else if (t >= 40) next = LOCK;
        break;
    case DRAIN_AUX:
        if (s.aux < 200 || t >= 22) next = LOCK;
        break;
    case LOCK: break;
    }
    if (p != next) c->elapsed = 0;
    c->phase = next;
    /* Never reconnect PPHV during shutdown. Keep only the required
       regulators powered from the isolated reservoir. */
    unsigned out = next == CHARGE ? PRE : next >= CONNECT && next <= RUN ? BYPASS : 0;
    if (next >= PLATEAU && next < LOCK) out |= VCC;
    if (next >= OSC && next <= LOWER) out |= AUX;
    if (next >= BOOST && next <= DRAIN_IO) out |= HIGH;
    if (next >= LOAD && next <= RESET) out |= IO;
    if (next == RUN) out |= RELEASE;
    return out;
}
