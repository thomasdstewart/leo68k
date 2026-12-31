#include "devices.h"
#include "../../rom/card.h"

// DS3231 register 0 through 6. Year is relative to 2000, with no century bit.
#define EPOCH_2000 946684800u
#define EPOCH_2100 4102444800u
#define OSC_STOP 0x80

static unsigned days(unsigned year, unsigned month) {
    static const uint8_t length[] = {31,28,31,30,31,30,31,31,30,31,30,31};
    return length[month-1] + (month == 2 && year % 4 == 0);
}

static unsigned decimal(uint8_t bcd) {
    return bcd % 16 > 9 || bcd / 16 > 9 ? 255 : (bcd / 16) * 10 + bcd % 16;
}

static uint8_t bcd(unsigned n) {
    return 16 * (n / 10) + n % 10;
}

static bool clock_job(job_t *job) {
    uint8_t data[7], status;
    if (!rtc_read(0x0f, &status, 1)) return false;
    if (job->command == 1) {
        if ((status & OSC_STOP) || !rtc_read(0, data, 7)) return false;
        unsigned sec = decimal(data[0]), min = decimal(data[1]), hour = decimal(data[2]);
        if (data[2] & 0x40) {
            hour = decimal(data[2] & 0x1f);
            if (!hour || hour > 12 || (data[2] & 0x80)) return false;
            hour = hour % 12 + (data[2] & 0x20 ? 12 : 0);
        }
        unsigned day = decimal(data[4]), month = decimal(data[5]), year = decimal(data[6]);
        if (sec >= 60 || min >= 60 || hour >= 24 || year >= 100 || month < 1 || month > 12 ||
            !day || day > days(year, month) || data[3] < 1 || data[3] > 7) return false;
        unsigned total = year * 365 + (year + 3) / 4 + day - 1;
        for (unsigned m = 1; m < month; ++m) total += days(year, m);
        job->argument = EPOCH_2000 + total * 86400 + hour * 3600 + min * 60 + sec;
        return true;
    }
    if (job->argument < EPOCH_2000 || job->argument >= EPOCH_2100) return false;
    uint32_t t = job->argument - EPOCH_2000;
    data[0] = bcd(t % 60);
    data[1] = bcd(t / 60 % 60);
    data[2] = bcd(t / 3600 % 24);
    unsigned left = t / 86400, year = 0, month = 1;
    data[3] = (left + 6) % 7 + 1; // Sunday = 1
    while (left >= 365 + (unsigned)(year % 4 == 0)) {
        left -= 365 + (year % 4 == 0);
        ++year;
    }
    while (left >= days(year, month)) left -= days(year, month++);
    data[4] = bcd(left + 1);
    data[5] = bcd(month);
    data[6] = bcd(year);
    status &= ~OSC_STOP;
    return rtc_write(0, data, 7) && rtc_write(0x0f, &status, 1);
}

// SPI-mode SDHC/SDXC. Keep CS asserted through each response and data packet.
static void release_card(void) {
    card_select(false);
    card_byte(0xff);
}

static uint8_t command(unsigned cmd, uint32_t arg) {
    release_card();
    card_select(true);
    // CRC7 x^7+x^3+1, left aligned. Also covers the address on writes.
    uint8_t crc = 0;
    for (int shift = 32; shift >= 0; shift -= 8) {
        uint8_t byte = shift == 32 ? 0x40 | cmd : arg >> shift;
        card_byte(byte);
        crc ^= byte;
        for (int bit = 0; bit < 8; ++bit)
            crc = (crc << 1) ^ ((crc & 0x80) ? 0x12 : 0);
    }
    card_byte(crc | 1);
    for (unsigned i = 0; i < 10; ++i) {
        uint8_t reply = card_byte(0xff);
        if (!(reply & 0x80)) return reply;
    }
    return 0xff;
}

static uint32_t response32(void) {
    uint32_t word = 0;
    for (int i = 0; i < 4; ++i) word = word << 8 | card_byte(0xff);
    return word;
}

static uint16_t crc_byte(uint16_t crc, uint8_t data) {
    crc ^= (uint16_t)data << 8;
    for (int bit = 0; bit < 8; ++bit)
        crc = (crc << 1) ^ ((crc & 0x8000) ? 0x1021 : 0);
    return crc;
}

static unsigned packet(unsigned cmd, uint32_t arg, uint8_t *dest, unsigned size) {
    uint8_t response = command(cmd, arg);
    if (response == 0xff) return SD_TIMEOUT;
    if (response & 0x20) return SD_RANGE;
    if (response) return SD_TRANSPORT;
    uint32_t start = now_us();
    for (unsigned i = 0;; ++i) {
        if (!card_present()) return SD_ABSENT;
        if (now_us() - start >= 100000) return SD_TIMEOUT;
        uint8_t token = card_byte(0xff);
        if (token == 0xfe) break;
        if (token != 0xff) return SD_TRANSPORT;
        if (i % 64 == 0) pump_serial();
    }
    uint16_t crc = 0;
    for (unsigned i = 0; i < size; ++i) {
        if (i % 64 == 0) pump_serial();
        dest[i] = card_byte(0xff);
        crc = crc_byte(crc, dest[i]);
    }
    uint16_t expected = (uint16_t)card_byte(0xff) << 8;
    expected |= card_byte(0xff);
    return crc == expected ? SD_OK : SD_TRANSPORT;
}

static unsigned initialize(card_t *card) {
    card_speed(400000);
    card_select(false);
    for (int i = 0; i < 10; ++i) card_byte(0xff);
    uint8_t r = command(0, 0);
    if (r != 1) return r == 0xff ? SD_TIMEOUT : SD_TRANSPORT;
    if (command(8, 0x1aa) != 1 || response32() != 0x1aa) return SD_PROTOCOL;
    uint32_t start = now_us();
    do {
        pump_serial();
        if (!card_present()) return SD_ABSENT;
        if (now_us() - start >= 1000000) return SD_TIMEOUT;
        if (command(55, 0) > 1) return SD_TRANSPORT;
        r = command(41, 1u << 30);
    } while (r == 1);
    if (r) return SD_TRANSPORT;
    // Reject byte addressing, a missing power-up indication, or a card
    // that cannot cover both sides of the 3.3 V boundary (OCR bits 20/21).
    if (command(59, 1)) return SD_PROTOCOL;
    if (command(58, 0)) return SD_TRANSPORT;
    const uint32_t required = (3u << 30) | (3u << 20);
    if ((response32() & required) != required) return SD_PROTOCOL;
    release_card();
    card_speed(10000000);
    uint8_t csd[16];
    unsigned err = packet(9, 0, csd, sizeof csd);
    if (err) return err;
    if ((csd[0] >> 6) != 1) return SD_PROTOCOL;
    unsigned csize = ((csd[7] & 63) << 16) | (csd[8] << 8) | csd[9];
    card->sectors = (uint64_t)(csize + 1) * 1024;
    return SD_OK;
}

/* SPI single-block write. Wait through programming and check the R2
 * status as well as the data-response token before reporting completion. */
static unsigned wait_ready(void) {
    uint32_t start = now_us();
    for (unsigned i = 0; ; ++i) {
        if (!card_present()) return SD_ABSENT;
        if (card_byte(0xff) == 0xff) return SD_OK;
        if (now_us() - start >= 500000) return SD_TIMEOUT;
        if (!(i % 64)) pump_serial();
    }
}

static unsigned flush_card(void) {
    card_select(true);
    unsigned err = wait_ready();
    if (err) return err;
    uint8_t r = command(13, 0);
    if (r == 0xff) return SD_TIMEOUT;
    return (card_byte(0xff) || r) ? SD_TRANSPORT : SD_OK;
}

static unsigned write_block(uint32_t lba, const uint8_t *block) {
    uint8_t r = command(24, lba);
    if (r == 0xff) return SD_TIMEOUT;
    if (r & 0x20) return SD_RANGE;
    if (r) return SD_TRANSPORT;
    card_byte(0xff);
    card_byte(0xfe);
    uint16_t crc = 0;
    for (unsigned i = 0; i < 512; i++) {
        if (!(i % 64)) {
            if (!card_present()) return SD_ABSENT;
            pump_serial();
        }
        card_byte(block[i]);
        crc = crc_byte(crc, block[i]);
    }
    card_byte(crc >> 8);
    card_byte(crc);
    for (unsigned i = 0; i < 10; i++) {
        r = card_byte(0xff);
        if (r != 0xff) {
            if ((r & 31) != 5) return SD_TRANSPORT;
            card_byte(0xff); // allow the programming busy interval to start
            return flush_card();
        }
    }
    return SD_TIMEOUT;
}

/* Only called by the peripheral worker, never by USB callbacks. */
unsigned card_operation(card_t *card, unsigned cmd, uint32_t lba, uint8_t *block) {
    unsigned err = SD_OK;
    if (!card_present()) err = SD_ABSENT;
    else if (card->uncertain) err = SD_CHANGED;
    else if (!card->sectors) err = initialize(card);
    if (!err && card->sectors < LEO_SD_ROOT + LEO_SD_ROOT_BLOCKS) err = SD_RANGE;
    if (!err && (cmd == 17 || cmd == 24) && lba >= card->sectors) err = SD_RANGE;
    if (!err) {
        switch (cmd) {
        case 10: err = packet(10, 0, block, 16); break;
        case 17: err = packet(17, lba, block, 512); break;
        case 24: err = write_block(lba, block); break;
        case 13: err = flush_card(); break;
        default: err = SD_PROTOCOL;
        }
    }
    release_card();
    if (!card_present()) err = SD_ABSENT;
    // A card may still be programming after a lost response. Never
    // restart it with CMD0 until physical removal or a board restart.
    if (err && (cmd == 24 || cmd == 13)) card->uncertain = true;
    if (err) card->sectors = 0;
    return err;
}

static unsigned cpu_job(bridge_t *b, card_t *card) {
    unsigned lba = get32(b->reg + REG(SD_LBA_3));
    if (b->owner == MOUNTED && (card->changed || !card->layout)) return SD_CHANGED;
    if (b->sd.command == 3) return flush_card();
    if (lba >= card->sectors) return SD_RANGE;
    if (b->sd.command == 2) {
        if (b->owner != MOUNTED || !card->layout) return SD_OWNED;
        if (lba - LEO_SD_ROOT >= LEO_SD_ROOT_BLOCKS) return SD_RANGE;
        return write_block(lba, b->block);
    }
    unsigned err = packet(17, lba, b->block, REG(BLOCK_BYTES));
    if (!lba)
        card->layout = !err && provisioned(b->block) &&
                       card->sectors >= LEO_SD_ROOT + LEO_SD_ROOT_BLOCKS;
    return err;
}

void devices_poll(bridge_t *b, card_t *card) {
    bool present = card_present();
    if (b->present != present) {
        b->present = present;
        b->generation++;
        card->sectors = 0;
        card->uncertain = false;
        card->layout = false;
        if (b->owner == MOUNTED) card->changed = true;
    }
    if (b->rtc.state == REQUEST) {
        b->rtc.error = !clock_job(&b->rtc);
        b->rtc.state = COMPLETE;
    }
    if (b->sd.state != REQUEST) {
        if (b->upload.pending || b->owner == PARKED || b->owner == MANAGEMENT_SD)
            upload_poll(b, card);
        else b->upload.aborted = false;
        if (!present) clear_removal();
        return;
    }
    unsigned err = SD_OK;
    if (!b->present) err = SD_ABSENT;
    else if (card->uncertain) err = SD_CHANGED;
    else if (!card->sectors) err = initialize(card);
    if (!err) {
        err = cpu_job(b, card);
        if (b->sd.command != 1 && (err == SD_TIMEOUT || err == SD_TRANSPORT))
            card->uncertain = true;
    }
    release_card();
    if (!card_present()) {
        err = SD_ABSENT;
        if (b->present) b->generation++;
        b->present = false;
        card->layout = false;
        if (b->owner == MOUNTED) card->changed = true;
    }
    if (err) card->sectors = 0;
    b->cursor = 0; // BUSY excludes bus-core staging until COMPLETE.
    b->sd.result = (b->present ? MEDIA : 0) | (err ? ERROR : b->sd.command == 1 ? DONE | DATA_READY : DONE);
    b->sd.error = err;
    b->sd.state = COMPLETE;
}
