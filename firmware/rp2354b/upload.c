/* CDC 1 SD updates. Only devices_poll (core 0) calls this worker.
 * A USB pump in a busy wait can revoke, but cannot re-enter this code. */
#include <stdio.h>
#include <string.h>
#include "devices.h"
#include "serial.h"
#include "../../rom/card.h"

#define LEASE_US 60000000u

static void answer(const upload_t *u, const char *status, unsigned value) {
    char buf[64];
    int n = snprintf(buf, sizeof buf, "SD %s %08X %08X %08X\r\n",
                     status, u->token, value, u->active);
    if (u->connected && n > 0 && (unsigned)n < sizeof buf &&
        channel_space(MANAGEMENT) >= (unsigned)n)
        for (int i = 0; i < n; i++) channel_write(MANAGEMENT, buf[i]);
}

/* The release store follows the last SPI operation. Require a fresh
 * initialization and a fresh monitor load before any further use. */
static void release(bridge_t *b, card_t *card) {
    upload_t *u = &b->upload;
    card->sectors = 0;
    card->layout = false;
    b->generation++;
    u->token = u->blocks = u->next = u->chars = 0;
    u->parked = u->pending = u->verified = u->aborted = false;
    b->owner = CPU;
}

static bool operation(upload_t *u, card_t *card, unsigned cmd, unsigned lba, uint8_t *data) {
    return !u->aborted && card_present() &&
           !card_operation(card, cmd, lba, data) && !u->aborted;
}

static bool identity(upload_t *u, card_t *card) {
    return operation(u, card, 10, 0, u->block) && same_bytes(u->block, u->cid, 16) &&
           operation(u, card, 17, 0, u->block) && provisioned(u->block);
}

/* Distinguish invalid contents (try the older record) from transient
 * read errors (never infer which copy is safe to overwrite). */
static int verify_slot(upload_t *u, card_t *card, unsigned slot, unsigned blocks,
                       const uint8_t *digest) {
    struct sha256 hash;
    struct layout layout;
    unsigned size = 0;
    sha_start(&hash);
    for (unsigned i = 0; i < blocks; i++) {
        if (!operation(u, card, 17, slot_lba(slot)+i, u->block)) return -1;
        if (i == 0 && !(size = envelope(u->block, blocks))) return 0;
        if (i == 1 && !decode_elf(&layout, u->block, size)) return 0;
        if (i+1 == blocks && size % 512 && !zeros(u->block+size%512, 512-size%512))
            return 0;
        sha_sector(&hash, u->block);
    }
    return sha_matches(&hash, blocks, digest);
}

static bool acquire(upload_t *u, card_t *card) {
    struct record r[2];
    if (!operation(u, card, 13, 0, NULL) ||
        !operation(u, card, 10, 0, u->cid) || !identity(u, card)) return false;
    for (unsigned i = 0; i < 2; i++) {
        if (!operation(u, card, 17, record_lba(i), u->block)) return false;
        decode_record(&r[i], i, u->block);
    }
    unsigned first = r[1].generation > r[0].generation;
    for (unsigned n = 0; n < 2; n++) {
        unsigned i = first ^ n;
        if (!r[i].generation) continue;
        int valid = verify_slot(u, card, i, r[i].blocks, r[i].digest);
        if (valid < 0) return false;
        if (valid) {
            u->generation = r[i].generation;
            u->active = i;
            u->slot = i ^ 1;
            u->token = session_token();
            return u->token != 0;
        }
    }
    return false;
}

static bool publish(upload_t *u, card_t *card, bool commit) {
    unsigned lba = record_lba(u->slot);
    if (!identity(u, card)) return false;
    memset(u->block, 0, 512);
    if (commit) {
        put32(u->block, 0x4c534432);
        put32(u->block+4, u->slot);
        put32(u->block+8, u->generation+1);
        put32(u->block+12, u->blocks);
        memcpy(u->block+16, u->digest, 32);
        put32(u->block+508, check_crc(u->block, 508));
    }
    if (!operation(u, card, 24, lba, u->block) ||
        !operation(u, card, 13, 0, NULL) ||
        !operation(u, card, 17, lba, u->block)) return false;
    if (!commit) return zeros(u->block, 512);
    struct record record;
    return decode_record(&record, u->slot, u->block) &&
           record.generation == u->generation+1 && record.blocks == u->blocks &&
           same_bytes(record.digest, u->digest, 32);
}

static void execute(bridge_t *b, card_t *card) {
    upload_t *u = &b->upload;
    uint8_t *p = u->frame;
    unsigned len = (u->chars-2)/2 - 4;
    unsigned token = get32(p+1), seq = get32(p+5);
    if (check_crc(p, len) != get32(p+len)) {
        answer(u, "CRC", u->next);
        return;
    }
    if (*p == 'Q' && !token && !seq && len == 9) {
        if (!u->token) {
            b->owner = MANAGEMENT_SD;
            if (!acquire(u, card)) goto failed;
        }
        answer(u, u->verified ? "VERIFIED" : u->blocks ? "NEXT" : "READY",
               u->blocks ? u->next : u->generation);
        return;
    }
    if (!u->token || token != u->token) {
        answer(u, "SESSION", 0);
        return;
    }
    if (*p == 'X' && len == 9 && !seq) {
        answer(u, "CANCEL", u->next);
        release(b, card);
        return;
    }
    if (*p == 'B' && len == 41 && !u->blocks && seq >= 2 &&
        seq <= LEO_SD_SLOT_BLOCKS && u->generation != 0xffffffffu) {
        if (!publish(u, card, false)) goto failed;
        u->blocks = seq;
        memcpy(u->digest, p+9, 32);
        answer(u, "NEXT", 0);
        return;
    }
    if (*p == 'D' && len == 521 && seq < u->blocks && !u->verified) {
        unsigned lba = slot_lba(u->slot)+seq;
        if (seq == u->next) {
            if (!operation(u, card, 24, lba, p+9)) goto failed;
            u->next++;
        } else if (seq+1 == u->next) {
            if (!operation(u, card, 17, lba, u->block) ||
                !same_bytes(u->block, p+9, 512)) goto failed;
        } else goto order;
        answer(u, "NEXT", u->next);
        return;
    }
    if (*p == 'V' && len == 9 && u->blocks && seq == u->blocks && seq == u->next) {
        if (!operation(u, card, 13, 0, NULL) ||
            verify_slot(u, card, u->slot, u->blocks, u->digest) != 1) goto failed;
        u->verified = true;
        answer(u, "VERIFIED", seq);
        return;
    }
    if (*p == 'C' && len == 41 && u->verified && seq == u->blocks &&
        same_bytes(p+9, u->digest, 32)) {
        if (!publish(u, card, true)) goto failed;
        u->active = u->slot;
        answer(u, "COMMITTED", u->generation+1);
        release(b, card);
        return;
    }
order:
    answer(u, "ORDER", u->next);
    return;
failed:
    answer(u, "FAILED", u->next);
    release(b, card);
}

void upload_poll(bridge_t *b, card_t *card) {
    upload_t *u = &b->upload;
    unsigned owner = b->owner;
    if (owner != PARKED && owner != MANAGEMENT_SD) {
        if (u->pending) {
            answer(u, "BUSY", 0);
            u->pending = false;
            u->chars = 0;
        }
        u->aborted = false;
        return;
    }
    if (!u->parked) {
        u->parked = true;
        u->last = now_us();
    }
    if (!b->present || u->aborted || now_us()-u->last >= LEASE_US) {
        if (u->pending && !u->aborted) answer(u, b->present ? "EXPIRED" : "ABSENT", 0);
        release(b, card);
        return;
    }
    if (u->pending) {
        execute(b, card);
        u->chars = 0;
        u->pending = false;
        u->last = now_us();
    }
}
