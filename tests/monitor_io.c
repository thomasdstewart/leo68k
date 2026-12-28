/* The RP2354B register engine is real. Replace the SPI worker with disk
   sectors supplied by the emulator, completing each request one poll later. */
#include <string.h>
#include "io.h"

static bridge_t bus;

void init_bridge(void) {
    bridge_reset(&bus);
    bus.present = true;
}

void connect_console(void) { bus.serial[CONSOLE].link = true; }

int input_byte(unsigned c) { return serial_receive(&bus.serial[CONSOLE], c); }
int output_byte(void) {
    uint8_t c;
    return serial_transmit(&bus.serial[CONSOLE], &c) ? c : -1;
}

int access_register(unsigned request) {
    for (unsigned i = 0; i < BRIDGE_PHASES; ++i) bridge_poll(&bus, i);
    return bridge_access(&bus, request | (1u << 25), true);
}

unsigned requested_sector(void) {
    unsigned lba = 0;
    for (unsigned i = 0; i < 4; i++) lba = lba << 8 | bus.reg[REG(SD_LBA_3)+i];
    return lba;
}

void complete_sector(const void *data) {
    if (data) memcpy(bus.block, data, sizeof bus.block);
    bus.sd.result = MEDIA | (data ? DONE | DATA_READY : ERROR);
    bus.sd.error = data ? SD_OK : SD_ABSENT;
    bus.sd.state = COMPLETE;
}

void disconnect_console(void) { bus.serial[CONSOLE].link = false; }

void seed_ticks(uint32_t value) { bus.ticks = value; }

void advance_ms(unsigned count) {
    while (count--) bridge_timer(&bus);
}

void release_card(void) {
    bus.generation++;
    bus.owner = CPU;
}
