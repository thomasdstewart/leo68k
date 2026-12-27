/* Compile the same flasher with the bus replaced by a strict SST command model. */
#include <assert.h>
#include <string.h>
#define FLASH_TEST
#include "../rom/flash.c"

static uint8_t chip[LEO_ROM_SIZE], image[LEO_ROM_SIZE];
static int phase, id, stuck, corrupt, erases, programs, polls;

uint8_t read_rom(uint32_t offset) {
    assert(offset < sizeof chip && phase == 0);
    if (id) return offset ? id : 0xbf;
    if (stuck && erases) return 0;
    if (polls) { --polls; return chip[offset] ^ 0xc0; }
    return chip[offset];
}

void write_rom(uint32_t offset, uint8_t data) {
    assert(offset < sizeof chip && polls == 0);
    if (id) {
        assert(data == 0xf0);
        id = 0;
        return;
    }
    switch (phase) {
    case 0: case 3: assert(offset == 0x5555 && data == 0xaa); ++phase; break;
    case 1: case 4: assert(offset == 0x2aaa && data == 0x55); ++phase; break;
    case 2:
        assert(offset == 0x5555);
        if (data == 0x90) { id = stuck == 2 ? 0xb6 : 0xb7; phase = 0; }
        else if (data == 0x80) phase = 3;
        else { assert(data == 0xa0); phase = 6; }
        break;
    case 5:
        assert(data == 0x30 && offset == (erases ? 0 : SECTOR));
        memset(chip + offset, 0xff, SECTOR);
        if (corrupt && erases) chip[SECTOR] ^= 1;
        ++erases;
        polls = 3;
        phase = 0;
        break;
    case 6:
        assert(chip[offset] == 0xff && data != 0xff);
        chip[offset] = data;
        ++programs;
        polls = 2;
        phase = 0;
        break;
    default: assert(0);
    }
}

int main(void) {
    memset(image, 0xff, sizeof image);
    memset(chip, 0xff, sizeof chip);
    image[0] = 2;
    image[SECTOR] = 0x80;
    image[2*SECTOR-1] = 0;
    uint32_t crc = image_crc(image);
    stuck = 2;
    assert(!program_image(image, crc) && !id && !erases);
    stuck = 1;
    assert(!program_image(image, crc) && erases == 1 && programs == 0);
    stuck = polls = erases = 0;
    corrupt = 1;
    assert(!program_image(image, crc) && erases == 2 && programs == 3);
    erases = programs = corrupt = 0;
    chip[0] = 0xff;
    assert(program_image(image, crc) && erases == 2 && programs == 3);
    assert(!memcmp(chip, image, sizeof chip));
    assert(program_image(image, crc) && erases == 2 && programs == 3);
    assert(!program_image(image, crc ^ 1));
}
