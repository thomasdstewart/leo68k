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
    char buf[48];
    if (management && channel_space(MANAGEMENT) >= sizeof buf && channel_read(MANAGEMENT) == '?') {
        int n = snprintf(buf, sizeof buf, "leo68k ready=%u media=%u service=%u\r\n",
                         (unsigned)ready, b->present, longest);
        if (n > 0 && (unsigned)n < sizeof buf)
            for (int i = 0; i < n; ++i) channel_write(MANAGEMENT, buf[i]);
    }
}
