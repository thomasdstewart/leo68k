#include "serial.h"
#include <stdio.h>

static bool exchange(serial_t *port, unsigned id) {
    bool received = false;
    for (unsigned i = 0; i < REG(FIFO_BYTES); ++i) {
        // Preserve USB backpressure during a binary upload.
        if (id == MANAGEMENT && port->rx.head - port->rx.tail >= REG(FIFO_BYTES)) break;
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

// SD + hex(op, token, sequence, payload, CRC32) + LF. Consume a bad
// line through LF. No payload byte is passed to the reset/flash parser.
static void sd_byte(upload_t *u, int c) {
    if (!u->chars) {
        u->chars = 1;
        u->poisoned = false;
        return;
    }
    if (c == '\n') {
        if (u->poisoned || u->chars < 28 || (u->chars & 1)) {
            u->chars = 0;
            reply("SD FRAME\r\n", 10);
        } else u->pending = true;
        return;
    }
    if (u->poisoned) return;
    if (u->chars == 1) {
        u->poisoned = c != 'D';
    } else {
        unsigned index = (u->chars-2)/2;
        int n = c >= '0' && c <= '9' ? c-'0' :
                c >= 'A' && c <= 'F' ? c-'A'+10 : -1;
        if (index >= sizeof u->frame || n < 0) u->poisoned = true;
        else if (u->chars & 1) u->frame[index] |= n;
        else u->frame[index] = n << 4;
    }
    ++u->chars;
}

// A mismatch poisons the entire line, including embedded NULs and suffixes.
// An expired or interrupted command cannot be completed by a late newline.
static void command(bridge_t *b, serial_clock_t *clock, uint32_t now,
                    bool ready, unsigned longest) {
    static const char key[] = "RESET 68030", flash[] = "FLASH 68030";
    enum { LENGTH = sizeof key - 1, CR = LENGTH + 1, INVALID = CR + 1 };
    unsigned pos = clock->matched;
    if (pos && (!ready || now - clock->started >= 1000000))
        pos = clock->matched = INVALID;
    if (b->upload.pending) return;
    int c = channel_read(MANAGEMENT);
    if (c < 0) return;
    if (b->upload.chars || (!pos && c == 'S')) {
        sd_byte(&b->upload, c);
        return;
    }
    if (!pos) {
        clock->started = now;
        clock->selecting_flash = c == 'F';
    }
    if (c == '?') {
        char buf[48];
        int n = snprintf(buf, sizeof buf, "leo68k ready=%u media=%u service=%u\r\n",
                         (unsigned)ready, b->present, longest);
        if (n > 0 && (unsigned)n < sizeof buf) reply(buf, n);
        if (pos) clock->matched = INVALID;
    } else if (c == '\n') {
        clock->matched = 0;
        if (pos != LENGTH && pos != CR) return;
        if (!ready || b->owner != CPU || b->sd.state != IDLE || b->rtc.state != IDLE) {
            reply("busy\r\n", 6);
            return;
        }
        if (clock->selecting_flash) {
            serial_t *port = &b->serial[CONSOLE];
            if (port->link || port->rx.head != port->rx.tail || port->tx.head != port->tx.tail) {
                reply("busy\r\n", 6);
                return;
            }
            // Only a hardware restart leaves this state, even on USB loss.
            clock->flash = true;
            reply("FLASH LINK\r\n", 12);
            return;
        }
        management_reset();
        // Normally the supervisor has already stopped U4. JP3 has no sense pin.
        reply("reset requested\r\n", 17);
    } else if (ready && pos < LENGTH && c == (clock->selecting_flash ? flash : key)[pos]) {
        clock->matched++;
    } else {
        clock->matched = pos == LENGTH && c == '\r' ? CR : INVALID;
    }
}

void serial_poll(bridge_t *b, serial_clock_t *clock, uint32_t now,
                 bool console, bool management, bool ready, unsigned longest) {
    if (clock->flash) {
        b->serial[CONSOLE].link = management ? 5 : 0; // LINK and FLASH in STATUS
        if (management) exchange(&b->serial[CONSOLE], MANAGEMENT);
        return;
    }
    b->serial[CONSOLE].link = console;
    if (console) exchange(&b->serial[CONSOLE], CONSOLE);
    if (exchange(&b->serial[NETWORK], NETWORK)) {
        clock->last_rx = now;
        b->serial[NETWORK].link = true;
    } else if (now - clock->last_rx >= 30000000) {
        b->serial[NETWORK].link = false;
    }
    if (!management || !ready) {
        if (b->upload.connected) b->upload.aborted = true;
        if (!b->upload.pending) b->upload.chars = 0;
    }
    b->upload.connected = management && ready;
    if (management) command(b, clock, now, ready, longest);
    else clock->matched = 0;
}
