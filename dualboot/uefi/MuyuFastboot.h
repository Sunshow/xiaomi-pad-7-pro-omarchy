// SPDX-License-Identifier: MIT
// Read-only snapshot of the board driver's existing 20 ms hardware samples.
#ifndef MUYU_FASTBOOT_H
#define MUYU_FASTBOOT_H
#include <stdint.h>

#define MUYU_BUTTONS_GUID {0x6375807a,0xcac2,0x41f9,{0xa6,0x08,0x70,0x34,0xc0,0xc7,0xbe,0x11}}
#define MUYU_POLL_MS 20
#define MUYU_HOLD_SAMPLES (1000 / MUYU_POLL_MS + 1)

typedef struct {
  volatile uint32_t Released;
  volatile uint32_t Down;
} MUYU_BUTTONS;

static inline void MuyuSample (MUYU_BUTTONS *State, int AllReleased, int DownOnly)
{
  if (!DownOnly) State->Down = 0;
  else if (State->Down < MUYU_HOLD_SAMPLES) State->Down++;
  if (AllReleased) State->Released++;
}

static inline int MuyuHeld (const MUYU_BUTTONS *State, uint32_t AtPrompt)
{
  return State && State->Released != AtPrompt && State->Down >= MUYU_HOLD_SAMPLES;
}
#endif
