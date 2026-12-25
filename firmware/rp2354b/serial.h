#ifndef LEO_SERIAL_H
#define LEO_SERIAL_H
#include "io.h"

enum { MANAGEMENT = 2 };
typedef struct { uint32_t last_rx; } serial_clock_t;

// Non-blocking transport primitives. read returns -1 for an empty port.
int channel_read(unsigned id);
unsigned channel_space(unsigned id);
void channel_write(unsigned id, uint8_t byte);
void serial_poll(bridge_t *b, serial_clock_t *clock, uint32_t now,
                 bool console, bool management, bool ready, unsigned longest);
#endif
