#include "io.h"
#include <string.h>

enum { RX = 1, SPACE = 2, LINK = 4, OVERRUN = 8, FLASH = 16 };
enum { EMPTY_READ = 1, FULL_WRITE = 2, BAD_COMMAND = 4, CANCELLED = 8 };
enum { RUN = 1, PERIODIC = 2, EXPIRED = 1, MISSED = 2 };

// Report the resulting queue state from the same snapshot as the transfer.
// A concurrent change from the other core is picked up on the next poll.
static bool put(fifo_t *q, uint8_t byte, bool *space) {
    unsigned h = atomic_load_explicit(&q->head, memory_order_relaxed);
    unsigned used = h - atomic_load_explicit(&q->tail, memory_order_acquire);
    if (space) *space = used < REG(FIFO_BYTES) - 1;
    if (used == REG(FIFO_BYTES))
        return false;
    q->bytes[h % REG(FIFO_BYTES)] = byte;
    atomic_store_explicit(&q->head, h + 1, memory_order_release);
    return true;
}

static bool get(fifo_t *q, uint8_t *byte, bool *more) {
    unsigned t = atomic_load_explicit(&q->tail, memory_order_relaxed);
    unsigned used = atomic_load_explicit(&q->head, memory_order_acquire) - t;
    if (more) *more = used > 1;
    if (!used)
        return false;
    *byte = q->bytes[t % REG(FIFO_BYTES)];
    atomic_store_explicit(&q->tail, t + 1, memory_order_release);
    return true;
}

bool serial_receive(serial_t *s, uint8_t byte) {
    if (put(&s->rx, byte, NULL)) return true;
    atomic_fetch_add_explicit(&s->dropped, 1, memory_order_relaxed);
    return false;
}

bool serial_transmit(serial_t *s, uint8_t *byte) {
    return get(&s->tx, byte, NULL);
}

static uint32_t load_be(const uint8_t *p) {
    return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}

static void store_be(uint8_t *p, uint32_t x) {
    for (int i = 3; i >= 0; --i, x >>= 8) p[i] = x;
}

void bridge_reset(bridge_t *b) {
    // RUN resets both cores. Initialize before launching either service loop.
    memset(b, 0, sizeof *b);
    b->reg[REG(ID)] = REG(ID_RESET_VALUE);
    b->reg[REG(ABI)] = REG(ABI_RESET_VALUE);
    b->reg[REG(FEATURES)] = REG(FEATURES_RESET_VALUE);
    b->reg[REG(CONSOLE_STATUS)] = b->reg[REG(NETWORK_STATUS)] = SPACE;
}

static bool serial_irq(const uint8_t *port) {
    // Fold sticky overrun into the RX interrupt source.
    return (port[1] | ((port[1] & OVERRUN) >> 3)) & port[2] & (RX | SPACE);
}

// Only the bus core changes status. Maintain the four event bits at
// their sources, leaving FIFO conditions and diagnostics live at readout.
static uint8_t pending(const uint8_t *r) {
    return (serial_irq(r + REG(CONSOLE_DATA)) ? REG(IRQ_CONSOLE) : 0)
         | (serial_irq(r + REG(NETWORK_DATA)) ? REG(IRQ_NETWORK) : 0)
         | r[REG(IRQ_PENDING)]
         | (r[REG(DIAG_FLAGS)] ? REG(IRQ_DIAG) : 0);
}

uint8_t bridge_irq(const bridge_t *b) {
    return b->reg[REG(IRQ_MASK)] & pending(b->reg);
}

static inline __attribute__((always_inline)) void refresh_port(bridge_t *b, unsigned port) {
    serial_t *s = &b->serial[port];
    uint8_t *status = &b->reg[port ? REG(NETWORK_STATUS) : REG(CONSOLE_STATUS)];
    *status = (*status & (LINK | OVERRUN | FLASH)) | (s->rx.head != s->rx.tail ? RX : 0)
            | (s->tx.head - s->tx.tail < REG(FIFO_BYTES) ? SPACE : 0);
}

// A separate poll for less urgent link changes and sticky overflow flags.
static void refresh_link(bridge_t *b, unsigned port) {
    serial_t *s = &b->serial[port];
    uint8_t *status = &b->reg[port ? REG(NETWORK_STATUS) : REG(CONSOLE_STATUS)];
    unsigned dropped = atomic_load(&s->dropped);
    *status = (*status & ~(LINK | FLASH)) | (s->link * LINK) | (s->seen != dropped ? OVERRUN : 0);
    s->seen = dropped;
}

// Interleave a FIFO check between peripheral updates on the PIO core.
void bridge_poll(bridge_t *b, unsigned phase) {
    uint8_t *r = b->reg;
    if (phase < 2) {
        if (phase == 0) refresh_port(b, CONSOLE);
        else refresh_port(b, NETWORK);
        return;
    }
    if (phase == 6) {
        r[REG(SD_STATUS)] = (r[REG(SD_STATUS)] & ~MEDIA) | (b->present ? MEDIA : 0);
        return;
    }
    if (phase >= 4) {
        refresh_link(b, phase - 4);
        return;
    }
    if (phase == 2 && b->rtc.state == COMPLETE) {
        if (!b->rtc.error) store_be(r + REG(RTC_TIME_3), b->rtc.argument);
        r[REG(RTC_STATUS)] = b->rtc.error ? ERROR : DONE;
        b->rtc.state = IDLE;
        r[REG(IRQ_PENDING)] |= REG(IRQ_RTC);
    }
    if (phase == 2) return;
    if (b->sd.state == COMPLETE) {
        r[REG(SD_ERROR)] = b->sd.error;
        r[REG(SD_STATUS)] = (r[REG(SD_STATUS)] & MEDIA) | (b->sd.error ? ERROR : DONE | DATA_READY);
        b->cursor = 0;
        b->sd.state = IDLE;
        r[REG(IRQ_PENDING)] |= REG(IRQ_SD);
    }
}

void bridge_timer(bridge_t *b) {
    uint8_t *r = b->reg;
    if (!(r[REG(TIMER_CONTROL)] & RUN)) return;
    if (b->remaining == 1) {
        ++b->ticks;
        if (r[REG(TIMER_STATUS)] & EXPIRED) r[REG(TIMER_STATUS)] |= MISSED;
        r[REG(TIMER_STATUS)] |= EXPIRED;
        r[REG(IRQ_PENDING)] |= REG(IRQ_TIMER);
        b->remaining = b->divisor;
        if (!(r[REG(TIMER_CONTROL)] & PERIODIC)) r[REG(TIMER_CONTROL)] &= ~RUN;
    } else {
        --b->remaining;
    }
}

void bridge_panel(bridge_t *b, unsigned pin_levels) {
    uint8_t *r = b->reg;
    // J8 shorts the pulled-up switch inputs to ground when pressed.
    // Keep eight samples of both inputs interleaved. A bit can
    // change only if all eight samples disagree with its current level.
    b->samples = (b->samples << 2) | (~pin_levels & 3);
    unsigned changed = b->samples ^ (r[REG(PANEL_IN)] * 0x5555u);
    changed &= changed >> 8;
    changed &= changed >> 4;
    changed &= changed >> 2;
    changed &= 3;
    if (changed) {
        r[REG(PANEL_IN)] ^= changed;
        r[REG(PANEL_CHANGE)] |= changed;
        r[REG(IRQ_PENDING)] |= REG(IRQ_PANEL);
    }
}

static inline __attribute__((always_inline)) uint8_t port_access(bridge_t *b, unsigned index, unsigned offset, bool read, uint8_t value) {
    serial_t *s = &b->serial[index];
    uint8_t *port = b->reg + (index ? REG(NETWORK_DATA) : REG(CONSOLE_DATA));
    uint8_t result = 0;
    if (offset == 0) {
        if (read) {
            bool more;
            if (!get(&s->rx, &result, &more)) b->reg[REG(DIAG_FLAGS)] |= EMPTY_READ;
            if (!more) port[1] &= ~RX;
            else port[1] |= RX;
        } else {
            bool space;
            if (!put(&s->tx, value, &space)) b->reg[REG(DIAG_FLAGS)] |= FULL_WRITE;
            if (!space) port[1] &= ~SPACE;
            else port[1] |= SPACE;
        }
    } else if (read) {
        result = port[offset];
    } else if (offset == 2) {
        port[2] = value & REG(CONSOLE_CONTROL_WRITE_MASK);
    } else if (offset == 3 && (value & 1)) {
        port[1] &= ~OVERRUN;
    }
    return result;
}

static void submit(job_t *job, unsigned command, const uint8_t *argument) {
    job->command = command;
    job->argument = load_be(argument);
    job->state = REQUEST;
}

static void protocol_error(uint8_t *r) {
    r[REG(SD_STATUS)] = (r[REG(SD_STATUS)] & (MEDIA | DATA_READY)) | ERROR;
    r[REG(IRQ_PENDING)] |= REG(IRQ_SD);
    r[REG(SD_ERROR)] = SD_PROTOCOL;
    r[REG(DIAG_FLAGS)] |= BAD_COMMAND;
}

// A PIO push always consumes exactly one reply, even on cancellation.
uint8_t bridge_access(bridge_t *b, uint32_t request, bool offered) {
    uint8_t *r = b->reg;
    uint8_t a = request, value = request >> 8;
    bool read = request & (1u << 24);
    if (!offered || !(request & (1u << 25))) {
        r[REG(DIAG_FLAGS)] |= CANCELLED;
        return 0;
    }
    if (read && a == REG(IRQ_PENDING)) return pending(r);
    if (read && a == REG(IRQ_ACTIVE)) return bridge_irq(b);
    if (a >= sizeof b->reg) return 0; // The northbridge faults these offsets.
    bool rtc = a >= REG(RTC_COMMAND) && a <= REG(RTC_TIME_0);
    bool sd = a >= REG(SD_COMMAND) && a <= REG(SD_RESET);
    if ((!read || a == REG(SD_DATA)) &&
        ((rtc && (r[REG(RTC_STATUS)] & BUSY)) || (sd && (r[REG(SD_STATUS)] & BUSY)))) {
        r[REG(DIAG_FLAGS)] |= BAD_COMMAND;
        return 0;
    }
    if (!read && a == REG(RTC_COMMAND)) {
        if (value != 1 && value != 2) {
            r[REG(DIAG_FLAGS)] |= BAD_COMMAND;
            r[REG(RTC_STATUS)] = ERROR;
            r[REG(IRQ_PENDING)] |= REG(IRQ_RTC);
        } else {
            r[REG(RTC_STATUS)] = BUSY;
            r[REG(IRQ_PENDING)] &= ~REG(IRQ_RTC);
            submit(&b->rtc, value, r + REG(RTC_TIME_3));
        }
        return 0;
    }
    if (!read && a == REG(SD_COMMAND)) {
        if (value != 1 || (r[REG(SD_STATUS)] & DATA_READY)) {
            protocol_error(r);
        } else {
            r[REG(SD_ERROR)] = 0;
            r[REG(SD_STATUS)] = (r[REG(SD_STATUS)] & MEDIA) | BUSY;
            r[REG(IRQ_PENDING)] &= ~REG(IRQ_SD);
            submit(&b->sd, value, r + REG(SD_LBA_3));
        }
        return 0;
    }
    if (a >= REG(CONSOLE_DATA) && a <= REG(CONSOLE_CLEAR))
        return port_access(b, CONSOLE, a - REG(CONSOLE_DATA), read, value);
    if (a >= REG(NETWORK_DATA) && a <= REG(NETWORK_CLEAR))
        return port_access(b, NETWORK, a - REG(NETWORK_DATA), read, value);

    if (read) {
        switch (a) {
        case REG(TIMER_TICK_3): store_be(r + a, b->ticks); break;
        case REG(SD_DATA):
            if (!(r[REG(SD_STATUS)] & DATA_READY)) {
                protocol_error(r);
                return 0;
            }
            value = b->block[b->cursor++];
            if (b->cursor == REG(BLOCK_BYTES)) r[REG(SD_STATUS)] &= ~DATA_READY;
            return value;
        }
        return r[a];
    }

    switch (a) {
    case REG(SCRATCH): case REG(DIAG_SCRATCH): case REG(TIMER_DIV_HI):
        r[a] = value;
        break;
    case REG(IRQ_MASK): r[a] = value & REG(IRQ_MASK_WRITE_MASK); break;
    case REG(PANEL_OUT): b->lamps = r[a] = value & REG(PANEL_OUT_WRITE_MASK); break;
    case REG(TIMER_STATUS): case REG(PANEL_CHANGE): case REG(DIAG_FLAGS):
        r[a] &= ~value;
        if (!r[a] && a == REG(TIMER_STATUS)) r[REG(IRQ_PENDING)] &= ~REG(IRQ_TIMER);
        if (!r[a] && a == REG(PANEL_CHANGE)) r[REG(IRQ_PENDING)] &= ~REG(IRQ_PANEL);
        break;
    case REG(SD_STATUS): case REG(RTC_STATUS):
        r[a] &= ~(value & (DONE | ERROR));
        if (!(r[a] & (DONE | ERROR)))
            r[REG(IRQ_PENDING)] &= ~(a == REG(SD_STATUS) ? REG(IRQ_SD) : REG(IRQ_RTC));
        break;
    case REG(TIMER_DIV_LO):
        r[a] = value;
        b->remaining = b->divisor = (r[REG(TIMER_DIV_HI)] << 8) | value;
        if (!b->divisor) r[REG(TIMER_CONTROL)] &= ~RUN;
        break;
    case REG(TIMER_CONTROL):
        if (!b->divisor) value &= ~RUN;
        if ((value & RUN) && !(r[a] & RUN)) b->remaining = b->divisor;
        r[a] = value & REG(TIMER_CONTROL_WRITE_MASK);
        break;
    case REG(SD_DATA): protocol_error(r); break; // Writes are Step 17.
    case REG(SD_RESET):
        if (value & 1) {
            r[REG(SD_ERROR)] = 0;
            r[REG(SD_STATUS)] &= MEDIA;
            r[REG(IRQ_PENDING)] &= ~REG(IRQ_SD);
            b->cursor = 0;
        }
        break;
    default:
        if ((a >= REG(RTC_TIME_3) && a <= REG(RTC_TIME_0)) ||
            (a >= REG(SD_LBA_3) && a <= REG(SD_LBA_0))) r[a] = value;
    }
    return 0;
}
