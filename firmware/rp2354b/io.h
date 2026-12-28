#ifndef LEO_IO_H
#define LEO_IO_H
#include <stdbool.h>
#include <stdatomic.h>
#include <stdint.h>
#include "leo68k_map.h"

#define REG(name) LEO_SB_##name
enum { CONSOLE, NETWORK };
enum { BUSY = 1, DONE = 2, ERROR = 4, MEDIA = 8, DATA_READY = 16 };
enum { SD_OK, SD_ABSENT, SD_RANGE, SD_TRANSPORT, SD_TIMEOUT, SD_PROTOCOL, SD_OWNED, SD_CHANGED };
enum { CPU, PARKED, MANAGEMENT_SD, MOUNTED };
enum { IDLE, REQUEST, COMPLETE };

// One producer and one consumer. A release publishes bytes before the index.
typedef struct {
    uint8_t bytes[REG(FIFO_BYTES)];
    atomic_uint head, tail;
} fifo_t;

typedef struct {
    fifo_t rx, tx;
    atomic_uint link, dropped;
    unsigned seen;
} serial_t;

// Bus core publishes a request. Only the peripheral core owns its payload
// until it publishes a completion. No partial block reaches a CPU reader.
typedef struct {
    atomic_uint state;
    uint8_t command, error, result;
    uint32_t argument;
} job_t;

// Core 0 only. A complete line stays immutable while SPI pumps USB.
typedef struct {
    uint8_t frame[525], block[512], digest[32], cid[16];
    unsigned chars, token, active, generation, slot, blocks, next;
    uint32_t last;
    bool pending, connected, aborted, parked, verified, poisoned;
} upload_t;

typedef struct {
    serial_t serial[2];
    job_t rtc, sd;
    uint8_t block[REG(BLOCK_BYTES)];
    uint16_t cursor;
    atomic_uint present, lamps, owner, generation;

    // The bus core owns registers. While BUSY the worker may read frozen LBA bytes.
    uint8_t reg[LEO_IO_RESERVED_OFFSET];
    uint16_t divisor, remaining;
    uint32_t ticks;
    uint16_t samples;
    upload_t upload; // core 0 only
} bridge_t;

void bridge_reset(bridge_t *b);
uint8_t bridge_access(bridge_t *b, uint32_t request, bool offered);
enum { BRIDGE_PHASES = 7 };
void bridge_poll(bridge_t *b, unsigned phase);
void bridge_timer(bridge_t *b);
void bridge_panel(bridge_t *b, unsigned pin_levels);
uint8_t bridge_irq(const bridge_t *b);
bool serial_receive(serial_t *s, uint8_t byte);
bool serial_transmit(serial_t *s, uint8_t *byte);
#endif
