#include "tusb.h"

// Development identifiers only. Obtain an allocated VID/PID before distribution.
static const tusb_desc_device_t device = {
    .bLength = sizeof(tusb_desc_device_t), .bDescriptorType = TUSB_DESC_DEVICE,
    .bcdUSB = 0x0200, .bDeviceClass = TUSB_CLASS_MISC,
    .bDeviceSubClass = MISC_SUBCLASS_COMMON, .bDeviceProtocol = MISC_PROTOCOL_IAD,
    .bMaxPacketSize0 = 64, .idVendor = 0xcafe, .idProduct = 0x4001,
    .bcdDevice = 0x0100, .iManufacturer = 1, .iProduct = 2, .bNumConfigurations = 1
};

static const uint8_t config[] = {
    TUD_CONFIG_DESCRIPTOR(1, 4, 0, TUD_CONFIG_DESC_LEN + 2 * TUD_CDC_DESC_LEN,
                          TUSB_DESC_CONFIG_ATT_SELF_POWERED, 2),
    TUD_CDC_DESCRIPTOR(0, 3, 0x81, 8, 0x02, 0x82, 64),
    TUD_CDC_DESCRIPTOR(2, 4, 0x83, 8, 0x04, 0x84, 64)
};

const uint8_t *tud_descriptor_device_cb(void) { return (const uint8_t *)&device; }
const uint8_t *tud_descriptor_configuration_cb(uint8_t index) {
    return index ? NULL : config;
}

const uint16_t *tud_descriptor_string_cb(uint8_t index, uint16_t langid) {
    static const char *const names[] = {"", "leo68k", "RP2354B", "Console", "Management"};
    static uint16_t string[32];
    (void)langid;
    if (index >= sizeof names / sizeof *names) return NULL;
    unsigned n = 0;
    if (!index) string[++n] = 0x0409;
    else {
        const char *p = names[index];
        while (*p && n < 31) string[++n] = *p++;
    }
    string[0] = (TUSB_DESC_STRING << 8) | (2 + 2 * n);
    return string;
}
