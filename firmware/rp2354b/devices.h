#ifndef LEO_DEVICES_H
#define LEO_DEVICES_H
#include "io.h"

// Platform operations supplied by the Pico SDK adapter or a host fixture.
bool rtc_read(uint8_t reg, uint8_t *data, unsigned len);
bool rtc_write(uint8_t reg, const uint8_t *data, unsigned len);
bool card_present(void);
void card_select(bool active);
void card_speed(unsigned hz);
uint8_t card_byte(uint8_t tx);
uint32_t now_us(void);
void pump_serial(void);

typedef struct { uint64_t sectors; bool layout, changed, uncertain; } card_t;
unsigned card_operation(card_t *card, unsigned cmd, uint32_t lba, uint8_t *block);
void upload_poll(bridge_t *b, card_t *card);
void clear_removal(void);
uint32_t session_token(void);
void devices_poll(bridge_t *b, card_t *card);
#endif
