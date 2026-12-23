#ifndef KBL_HOTKEY_EVENTS_H
#define KBL_HOTKEY_EVENTS_H

#include <stdint.h>

#define KBL_HOTKEY_RING_SIZE 64

typedef struct {
    uint32_t sequence;
    uint32_t down;
    uint64_t timeNS;
} KBLHotkeyEvent;

typedef struct {
    uint32_t sequence;
    uint32_t count;
    KBLHotkeyEvent events[KBL_HOTKEY_RING_SIZE];
} KBLHotkeyEvents;

#endif
