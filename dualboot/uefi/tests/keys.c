// SPDX-License-Identifier: MIT
// Feed fixed observer register values rather than depending on host thread timing.
#include <assert.h>
#include <stdio.h>
#include "ShengSpmiKeys.h"
#include "../MuyuFastboot.h"

static volatile uint32_t core[0x3000/4], obs[0x8000/4];

static void status(int id, uint32_t done, uint8_t value) {
    volatile uint32_t *channel = obs + SK_OBS_APID_STRIDE*id/4;
    channel[SK_CMD/4] = 0;
    channel[SK_STATUS/4] = done;
    channel[SK_RDATA0/4] = value;
}

int main(void) {
    struct sk_arbiter arb = {core, obs, 0};
    struct sk_keys keys;
    core[0] = SK_VERSION_V7_MIN;
    core[SK_FEATURES/4] = 40;
    assert(sk_open(&arb, &keys) != 0);
    core[SK_APID_MAP/4 + 9] = (0x013 << 8) | 1;
    assert(!sk_open(&arb, &keys) && keys.pon == 9 && keys.gpio < 0);
    core[SK_APID_MAP/4 + 21] = (0x18d << 8) | 1;
    assert(!sk_open(&arb, &keys) && keys.pon == 9 && keys.gpio == 21);
    uint8_t pressed;
    for (int pon = 0; pon < 256; pon++) {
        for (int gpio = 0; gpio < 2; gpio++) {
            status(9, SK_STATUS_DONE, pon);
            status(21, SK_STATUS_DONE, gpio);
            uint8_t want = ((pon & 0x80) ? SK_KEY_POWER : 0) |
                           ((pon & 0x40) ? SK_KEY_VOLDOWN : 0) |
                           (!gpio ? SK_KEY_VOLUP : 0);
            assert(!sk_sample(&arb, &keys, &pressed) && pressed == want);
            assert(obs[SK_OBS_APID_STRIDE*9/4] == 0x8000100);
            assert(obs[SK_OBS_APID_STRIDE*21/4] == 0x8000100);
        }
    }
    status(21, 3, 1);
    assert(sk_sample(&arb, &keys, &pressed) == 2 && !pressed);
    status(9, 0, 0);
    assert(sk_sample(&arb, &keys, &pressed) == 1 && !pressed);
    struct sk_filter f = {0};
    for (int i = 0; i < 40; i++) {
        assert(sk_step(&f, SK_KEY_POWER, 4, 2) == (i == 1 ? SK_KEY_POWER : 0));
    }
    assert(!sk_step(&f, 0, 4, 2) && !sk_step(&f, 0, 4, 2));
    assert(!sk_step(&f, SK_KEY_VOLDOWN, 4, 2));
    assert(sk_step(&f, SK_KEY_VOLDOWN, 4, 2) == SK_KEY_VOLDOWN);
    puts("PASS SPMI mapping, 512 samples, timeout/error, debounce and held power");
    MUYU_BUTTONS keys_now = {0};
    assert(!MuyuHeld(NULL, 0));
    for (int i = 0; i < 60; i++) MuyuSample(&keys_now, 0, 1);
    assert(!MuyuHeld(&keys_now, 0)); // already held when the prompt opened
    MuyuSample(&keys_now, 1, 0);
    for (int i = 0; i < 50; i++) MuyuSample(&keys_now, 0, 1);
    assert(!MuyuHeld(&keys_now, 0));
    MuyuSample(&keys_now, 0, 0); // failed sample or more than one button
    for (int i = 0; i < 50; i++) MuyuSample(&keys_now, 0, 1);
    assert(!MuyuHeld(&keys_now, 0));
    MuyuSample(&keys_now, 0, 1);
    assert(MuyuHeld(&keys_now, 0));
    assert(!MuyuHeld(&keys_now, keys_now.Released));
    MuyuSample(&keys_now, 1, 0);
    assert(!MuyuHeld(&keys_now, 0));
    puts("PASS fresh physical hold, short press, interrupted sample, missing input, release");
}
