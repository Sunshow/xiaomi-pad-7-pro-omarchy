// SPDX-License-Identifier: MIT
// No device paths in the transaction. A valid hardware selector and exact
// copies of both GPTs are required before and after every state transition.
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

enum { BLOCK=4096, PAGES=14, SLOT_A=1, SLOT_B=2 };
struct snapshot { uint8_t data[PAGES][BLOCK]; };
struct image { const char *name, *device, *digest; uint64_t bytes; };
// The host simulator fills these buffers with synthetic data.
static struct snapshot ref_a, ref_b;
// Entries precede their CRC header. Backup precedes primary on each LUN.
static const unsigned order[]={1,0,4,3,7,8,6,11,12,10};
enum { STEPS=sizeof order/sizeof order[0] };
static bool allowed(unsigned i) {
    for (unsigned j=0;j<STEPS;j++) if (i==order[j]) return true;
    return false;
}
static bool layout_ok(void) {
    for (unsigned i=0;i<PAGES;i++)
        if (allowed(i) != (memcmp(ref_a.data[i],ref_b.data[i],BLOCK)!=0)) return false;
    return !memcmp(ref_a.data[1],ref_a.data[4],2*BLOCK) &&
           !memcmp(ref_b.data[1],ref_b.data[4],2*BLOCK) &&
           !memcmp(ref_a.data[7],ref_a.data[11],3*BLOCK) &&
           !memcmp(ref_b.data[7],ref_b.data[11],3*BLOCK);
}

static int selected(void);
static bool read_all(struct snapshot *v);
static _Alignas(BLOCK) struct snapshot observed;
static bool stable(int slot,const struct snapshot *expected) {
    return selected()==slot && read_all(&observed) &&
        !memcmp(expected,&observed,sizeof observed) && selected()==slot;
}

#ifdef WITH_COMMIT
static bool write_block(unsigned index,const uint8_t *next);
static bool move_to(int slot);
static bool save_verified(const struct snapshot *state);
static _Alignas(BLOCK) struct snapshot intent;
enum result { APPLIED=0, REFUSED=2, RESTORED=3, UNKNOWN=4, CONFIRMED_BY_READ=5 };

// Only accept bytes already present in the corresponding page of this
// operation. Changes in any other page, or an unreadable selector, stop I/O.
static bool reconcile(unsigned index,const uint8_t *candidate,int initial) {
    if (selected()!=initial || !read_all(&observed) || selected()!=initial) return false;
    for (unsigned i=0;i<PAGES;i++) {
        if (!memcmp(intent.data[i],observed.data[i],BLOCK)) continue;
        if (i!=index) return false;
        for (unsigned j=0;j<BLOCK;j++) {
            uint8_t c=observed.data[i][j];
            if (c!=intent.data[i][j] && c!=candidate[j]) return false;
        }
    }
    intent=observed;
    return true;
}
static enum result restore(unsigned count,int initial,const struct snapshot *start) {
    while (count) {
        unsigned i=order[--count];
        if (!memcmp(intent.data[i],start->data[i],BLOCK)) continue;
        if (!stable(initial,&intent) || !write_block(i,start->data[i])) return UNKNOWN;
        memcpy(intent.data[i],start->data[i],BLOCK);
        if (!stable(initial,&intent)) return UNKNOWN;
    }
    return stable(initial,start)?RESTORED:UNKNOWN;
}
static enum result transition(int destination) {
    if (!layout_ok() || (destination!=SLOT_A && destination!=SLOT_B)) return REFUSED;
    int initial=destination==SLOT_B?SLOT_A:SLOT_B;
    const struct snapshot *start=initial==SLOT_A?&ref_a:&ref_b;
    const struct snapshot *goal=destination==SLOT_B?&ref_b:&ref_a;
    if (!stable(initial,start) || !save_verified(start) || !stable(initial,start)) return REFUSED;
    intent=*start;
    for (unsigned n=0;n<STEPS;n++) {
        unsigned i=order[n];
        if (!stable(initial,&intent)) return UNKNOWN;
        bool ok=write_block(i,goal->data[i]);
        if (!reconcile(i,goal->data[i],initial)) return UNKNOWN;
        if (!ok || memcmp(intent.data[i],goal->data[i],BLOCK))
            return restore(n+1,initial,start);
    }
    if (!stable(initial,goal)) return UNKNOWN;
    bool ack=move_to(destination);
    // A lost reply after a successful change is not a reason to write again.
    if (stable(destination,goal) && stable(destination,goal))
        return ack?APPLIED:CONFIRMED_BY_READ;
    if (!ack && stable(initial,goal) && stable(initial,goal)) return restore(STEPS,initial,start);
    return UNKNOWN;
}
#endif
