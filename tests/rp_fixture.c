// Simulated pins and serial peripherals. The register and device code is
// compiled unchanged for this host fixture and for RP2354B.
#include <string.h>
#include <threads.h>
#include "devices.h"
#include "serial.h"

static bridge_t bus;
static serial_clock_t clock_state;
static unsigned usb_links, waveform;
static bool ready;

void reset_key(bool high) { waveform = waveform * 2 + high; }
void management_reset(void) { reset_sequence(); }
unsigned pulses(void) { return waveform; }
void reset_conditions(unsigned up, unsigned sd, unsigned rtc) {
    ready = up;
    bus.sd.state = sd;
    bus.rtc.state = rtc;
}

static int incoming[3];
static unsigned count[3];
static uint8_t outgoing[3][64];

static card_t card;
// Optional raw image backend. Supply a sector and its wire CRC, or -1.
typedef int (*sector_reader)(uint32_t, uint8_t *);
static sector_reader read_sector;
static int (*write_sector)(uint32_t, const uint8_t *);
static unsigned write_pos, flushes;
static uint8_t write_data[514];
void mount_writer(int (*writer)(uint32_t, const uint8_t *)) { write_sector = writer; }
unsigned flush_count(void) { return flushes; }
void clear_output(unsigned id) { count[id] = 0; }
static uint8_t image_csd[16];
static uint16_t image_crc;
void mount_image(sector_reader reader, const uint8_t *csd, uint16_t crc) {
    read_sector = reader;
    memcpy(image_csd, csd, sizeof image_csd);
    image_crc = crc;
}
static uint8_t clock_regs[16], sd_input[600];
static bool clock_online, selected, crc_enabled;
static unsigned mode, pos, cmd_len, sd_len, time_us;
static uint8_t cmd[6];

// Hold the SPI token off while the other host thread exercises the bus.
// Only the worker touches peripheral state. Synchronise the fixture itself
// independently of the real bridge's release/acquire protocol.
static atomic_bool hold_token, waiting;
void block_token(unsigned block) { hold_token = block; }
unsigned token_pending(void) { return waiting; }

void reset_fixture(void) {
    bridge_reset(&bus);
    clear_removal();
    card = (card_t){0};
    crc_enabled = false;
    mode = flushes = 0;
    write_sector = NULL;
    read_sector = NULL;
    selected = false;
    time_us = usb_links = waveform = 0;
    clock_state = (serial_clock_t){0};
    ready = true;
    for (unsigned i = 0; i < 3; ++i) {
        incoming[i] = -1;
        count[i] = 0;
    }
}

unsigned exchange(unsigned word, unsigned offered) { return bridge_access(&bus, word, offered); }
unsigned irq(void) { return bridge_irq(&bus); }
void poll_bus(void) {
    for (unsigned phase = 0; phase < BRIDGE_PHASES; ++phase) bridge_poll(&bus, phase);
}
void devices(void) { devices_poll(&bus, &card); }
void sample(unsigned inputs) { bridge_timer(&bus); bridge_panel(&bus, inputs); }
void set_ticks(unsigned ticks) { bus.ticks = ticks; }
void link_up(unsigned port) { bus.serial[port].link = 1; }
unsigned receive_byte(unsigned port, unsigned byte) { return serial_receive(&bus.serial[port], byte); }
int transmit_byte(unsigned port) {
    uint8_t byte;
    return serial_transmit(&bus.serial[port], &byte) ? byte : -1;
}

void rtc_online(unsigned online) { clock_online = online; }
void rtc_reg(unsigned index, unsigned value) { clock_regs[index] = value; }
bool rtc_read(uint8_t reg, uint8_t *data, unsigned len) {
    if (!clock_online || reg + len > sizeof clock_regs) return false;
    memcpy(data, clock_regs + reg, len);
    return true;
}
bool rtc_write(uint8_t reg, const uint8_t *data, unsigned len) {
    if (!clock_online || reg + len > sizeof clock_regs) return false;
    memcpy(clock_regs + reg, data, len);
    return true;
}

// Modes 0 absent, 1 normal, 2 stall token, 3 corrupt CRC, 4 stall ACMD41.
static bool removed;
void media(unsigned value) {
    if (!value && mode) removed = true;
    mode = value;
}
void clear_removal(void) { removed = false; }
uint32_t session_token(void) { static uint32_t token; return ++token; }
bool card_present(void) { return mode != 0 && !removed; }
void card_select(bool active) {
    if (active && selected) return;
    selected = active;
    cmd_len = pos = sd_len = write_pos = 0;
}
void card_speed(unsigned hz) { (void)hz; }
uint32_t now_us(void) { time_us += 100; return time_us; }
void usb(unsigned links) { usb_links = links; }
void inject(unsigned port, unsigned value) { incoming[port] = value; }
int output_byte(unsigned port, unsigned index) { return index < count[port] ? outgoing[port][index] : -1; }
void advance(unsigned us) { time_us += us; }
int channel_read(unsigned id) {
    int c = incoming[id];
    incoming[id] = -1;
    return c;
}
unsigned channel_space(unsigned id) { return 64 - count[id]; }
void channel_write(unsigned id, uint8_t byte) { outgoing[id][count[id]++] = byte; }
void pump_serial(void) {
    serial_poll(&bus, &clock_state, time_us, usb_links & 1, usb_links & 2, ready, 123);
}

static void packet(const uint8_t *bytes, unsigned size, uint16_t crc) {
    sd_input[sd_len++] = 0xfe;
    memcpy(sd_input + sd_len, bytes, size);
    sd_len += size;
    sd_input[sd_len++] = crc >> 8;
    sd_input[sd_len++] = crc;
}

uint8_t card_byte(uint8_t tx) {
    if (!selected) return 255;
    if (!cmd_len && tx == 255) return 255;
    if (cmd_len == 6) {
        if (pos < sd_len) return sd_input[pos++];
        if ((cmd[0] & 63) != 24) return 255;
        if (!write_pos) {
            if (tx == 0xfe) write_pos = 1;
            return 255;
        }
        if (write_pos <= sizeof write_data) {
            write_data[write_pos++ - 1] = tx;
            return 255;
        }
        if (write_pos++ == sizeof write_data + 1) {
            uint32_t lba = 0;
            for (unsigned i = 1; i <= 4; ++i) lba = (lba << 8) | cmd[i];
            uint16_t crc = 0;
            for (unsigned j = 0; j < 512; j++) {
                crc ^= write_data[j] << 8;
                for (int k = 0; k < 8; k++)
                    crc = (crc << 1) ^ ((crc & 0x8000) ? 0x1021 : 0);
            }
            if (mode == 5 || write_data[512] != crc >> 8 || write_data[513] != (crc & 255))
                return 11;
            return write_sector && !write_sector(lba, write_data) ? 5 : 13;
        }
        return mode == 6 || write_pos < 520 ? 0 : 255;
    }
    cmd[cmd_len++] = tx;
    if (cmd_len != 6) return 255;
    sd_input[sd_len++] = 0;
    // Independent bitwise long division over the entire received frame.
    unsigned remainder = 0;
    for (unsigned bit = 0; bit < 47; bit++) {
        remainder = (remainder << 1) | ((cmd[bit / 8] >> (7 - bit % 8)) & 1);
        if (remainder & 128) remainder ^= 0x89;
    }
    if (remainder || !(cmd[5] & 1)) { sd_input[0] = 8; return 255; }
    switch (cmd[0] & 63) {
    case 0: crc_enabled = false; sd_input[0] = cmd[5] == 0x95 ? 1 : 8; break;
    case 8:
        sd_input[0] = cmd[5] == 0x87 ? 1 : 8;
        memcpy(sd_input+1, cmd+1, 4);
        sd_len += 4;
        break;
    case 55: sd_input[0] = 1; break;
    case 41: sd_input[0] = mode == 4 ? 1 : 0; break;
    case 59:
        crc_enabled = mode != 8 && cmd[4] == 1;
        sd_input[0] = crc_enabled ? 0 : 4;
        break;
    case 58:
        memcpy(sd_input+1, "\xc0\xff\x80\x00", 4);
        if (mode == 9) sd_input[1] &= ~0x40;
        if (mode == 10) sd_input[2] &= ~0x10;
        if (mode == 11) sd_input[2] &= ~0x20;
        if (mode == 12) sd_input[1] &= ~0x80;
        sd_len += 4;
        break;
    case 9: {
        if (!crc_enabled) { sd_input[0] = 8; break; }
        const uint8_t csd[16] = {0x40};
        if (read_sector) packet(image_csd, sizeof image_csd, image_crc);
        else packet(csd, sizeof csd, CSD_CRC);
        break;
    }
    case 10: {
        const uint8_t cid[16] = {0};
        packet(cid, 16, 0);
        break;
    }
    case 13: flushes++; sd_input[sd_len++] = mode == 7 ? 1 : 0; break;
    case 24: break;
    case 17: {
        if (hold_token) {
            pump_serial();
            waiting = true;
            while (hold_token) {
                pump_serial();
                thrd_yield();
            }
            waiting = false;
        }
        if (read_sector) {
            uint32_t lba = 0;
            for (unsigned i = 1; i <= 4; ++i) lba = (lba << 8) | cmd[i];
            uint8_t data[512];
            int crc = read_sector(lba, data);
            if (crc < 0) sd_input[0] = 0x20;
            else packet(data, sizeof data, crc ^ (mode == 3));
            break;
        }
        if (cmd[1] || cmd[2] || cmd[3] != 1 || cmd[4] != 2) sd_input[0] = 0x20;
        if (mode == 2) break;
        uint8_t block[512];
        for (unsigned i = 0; i < 512; ++i) block[i] = i;
        packet(block, sizeof block, BLOCK_CRC ^ (mode == 3));
        break;
    }
    default: sd_input[0] = 4;
    }
    return 255;
}

// Deliver one host frame through the ordinary CDC poll loop.
int management_frame(const uint8_t *frame, unsigned len, uint8_t *reply) {
    count[2] = 0;
    for (unsigned i = 0; i < len; i++) {
        inject(2, frame[i]);
        pump_serial();
    }
    devices();
    poll_bus();
    memcpy(reply, outgoing[2], count[2]);
    return count[2];
}
