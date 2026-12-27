#include "serial.h"
#include <stdio.h>

static bool exchange(serial_t *port, unsigned id) {
    bool received = false;
    for (unsigned i = 0; i < REG(FIFO_BYTES); ++i) {
        int value = channel_read(id);
        if (value < 0) break;
        serial_receive(port, value);
        received = true;
    }
    for (unsigned i = 0; i < REG(FIFO_BYTES) && channel_space(id); ++i) {
        uint8_t byte;
        if (!serial_transmit(port, &byte)) break;
        channel_write(id, byte);
    }
    return received;
}

void reset_sequence(void) {
    for (unsigned i = 0; i < 3; ++i) {
        reset_key(true);
        reset_key(false);
    }
}

static void reply(const char *text, unsigned n) {
    if (channel_space(MANAGEMENT) >= n)
        for (unsigned i = 0; i < n; ++i) channel_write(MANAGEMENT, text[i]);
}

// A mismatch poisons the entire line, including embedded NULs and suffixes.
// An expired or interrupted command cannot be completed by a late newline.
static void command(bridge_t *b, serial_clock_t *clock, uint32_t now,
                    bool ready, unsigned longest) {
    static const char key[] = "RESET 68030";
    enum { LENGTH = sizeof key - 1, CR = LENGTH + 1, INVALID = CR + 1 };
    unsigned pos = clock->matched;
    if (pos && (!ready || now - clock->started >= 1000000))
        pos = clock->matched = INVALID;
    int c = channel_read(MANAGEMENT);
    if (c < 0) return;
    if (!pos) clock->started = now;
    if (c == '?') {
        char buf[48];
        int n = snprintf(buf, sizeof buf, "leo68k ready=%u media=%u service=%u\r\n",
                         (unsigned)ready, b->present, longest);
        if (n > 0 && (unsigned)n < sizeof buf) reply(buf, n);
        if (pos) clock->matched = INVALID;
    } else if (c == '\n') {
        clock->matched = 0;
        if (pos != LENGTH && pos != CR) return;
        if (!ready || b->sd.state != IDLE || b->rtc.state != IDLE) {
            reply("busy\r\n", 6);
            return;
        }
        management_reset();
        // Normally the supervisor has already stopped U4. JP3 has no sense pin.
        reply("reset requested\r\n", 17);
    } else if (ready && pos < LENGTH && c == key[pos]) {
        clock->matched++;
    } else {
        clock->matched = pos == LENGTH && c == '\r' ? CR : INVALID;
    }
}

void serial_poll(bridge_t *b, serial_clock_t *clock, uint32_t now,
                 bool console, bool management, bool ready, unsigned longest) {
    b->serial[CONSOLE].link = console;
    if (console) exchange(&b->serial[CONSOLE], CONSOLE);
    if (exchange(&b->serial[NETWORK], NETWORK)) {
        clock->last_rx = now;
        b->serial[NETWORK].link = true;
    } else if (now - clock->last_rx >= 30000000) {
        b->serial[NETWORK].link = false;
    }
    if (management) command(b, clock, now, ready, longest);
    else clock->matched = 0;
}
