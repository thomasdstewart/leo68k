#include <assert.h>
#include "policy.h"

static unsigned advance(struct control *c, struct sample s, unsigned ticks)
{
    while (--ticks) tick(c, s);
    return tick(c, s);
}

int main(void)
{
    unsigned offer = (400 << 10) | 500;
    unsigned order = (4 << 28) | (400 << 10) | 400;
    assert(contract_ok(offer, order));
    assert(!contract_ok(0, 0));
    assert(!contract_ok((400 << 10) | 300, order));
    assert(!contract_ok((300 << 10) | 500, order));
    assert(!contract_ok(offer | (3u << 30), order));
    assert(!contract_ok(offer, order | (1 << 26)));
    assert(!contract_ok(offer, order | (1 << 27)));
    assert(!contract_ok(offer, order - 1));
    struct control c = {0};
    struct sample s = {.pd=5000, .protection_ok=true};
    assert(!advance(&c, s, 500));
    s.pd = 20000;
    assert(!advance(&c, s, 500));
    s.contract = true;
    /* Protection power-good can lag controller reset. Stay unarmed. */
    s.protection_ok = false;
    assert(!advance(&c, s, 200) && c.phase == COLD);
    s.protection_ok = true;
    struct control dirty = {0};
    s.dvdd = 870;
    assert(!advance(&dirty, s, 100) && dirty.phase == LOCK);
    s.dvdd = 0;
    assert(!advance(&c, s, 99));
    assert(tick(&c, s) == PRE);
    struct control stuck = c;
    assert(!advance(&stuck, s, 15000) && stuck.phase == LOCK);
    s.bank = 18000;
    assert(advance(&c, s, 3000) == PRE);
    s.bank = 19700;
    assert(tick(&c, s) == BYPASS);
    assert(advance(&c, s, 25) == (BYPASS|VCC));
    s.vcc = 4000;
    assert(advance(&c, s, 210) == (BYPASS|VCC|AUX));
    s.aux = 3350;
    tick(&c, s);
    struct control no_clock = c;
    assert(advance(&no_clock, s, 8) == VCC);
    s.clock = true;
    assert(advance(&c, s, 13) == (BYPASS|VCC|AUX));
    assert(tick(&c, s) == (BYPASS|VCC|AUX|HIGH));
    s.vcc = 5190;
    assert(advance(&c, s, 110) == (BYPASS|VCC|AUX|HIGH));
    s.isolated = true;
    assert(tick(&c, s) == (BYPASS|VCC|AUX|HIGH|IO));
    s.io = 3400;
    assert(!(advance(&c, s, 2) & RELEASE));
    assert(tick(&c, s) & RELEASE);
    s.isolated = false;
    assert(advance(&c, s, 500) & RELEASE);
    for (unsigned fault=0; fault<8; ++fault) {
        struct control f = c;
        struct sample bad = s;
        switch (fault) {
        case 0: bad.pd = 0; break;
        case 1: bad.pd = 17999; break;
        case 2: bad.contract = false; break;
        case 3: bad.bank = 16200; break;
        case 4: bad.clock = false; break;
        case 5: bad.aux = 3100; break;
        case 6: bad.vcc = 4800; break;
        case 7: bad.io = 3000; break;
        }
        assert(tick(&f, bad) == (VCC|AUX|HIGH|IO));
        assert(tick(&f, s) == (VCC|AUX|HIGH|IO));
        struct sample down = s;
        down.isolated = true;
        assert(tick(&f, down) == (VCC|AUX|HIGH));
        down.io = 100;
        down.dvdd = 900;
        assert(tick(&f, down) == (VCC|AUX|HIGH));
        down.dvdd = 100;
        assert(tick(&f, down) == (VCC|AUX));
        down.vcc = 4000;
        assert(tick(&f, down) == VCC);
        down.aux = 0;
        assert(!tick(&f, down));
        assert(!advance(&f, s, 500) && f.phase == LOCK);
    }
    s.protection_ok = false;
    assert(!tick(&c, s) && c.phase == LOCK);
}
