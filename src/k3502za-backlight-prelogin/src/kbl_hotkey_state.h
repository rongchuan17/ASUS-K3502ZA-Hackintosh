#ifndef KBL_HOTKEY_STATE_H
#define KBL_HOTKEY_STATE_H

#include <stdint.h>
#include <objc/objc.h>

typedef struct {
    BOOL on;
    uint32_t savedLevel; // 1..3
    BOOL keyDown;
    BOOL longFired;
} BacklightSM;

// Returns the target hardware level (0..3) to apply, or -1 if no action.
static int smOnTapRelease(BacklightSM *sm) {
    if (!sm->keyDown) return -1;
    sm->keyDown = NO;
    if (sm->longFired) {
        sm->longFired = NO;
        return -1; // already adjusted while holding; release keeps current level
    }
    if (sm->on) {
        sm->on = NO;
        return 0;
    } else {
        if (sm->savedLevel < 1 || sm->savedLevel > 3) sm->savedLevel = 2;
        sm->on = YES;
        return (int)sm->savedLevel;
    }
}

static int smOnHoldStart(BacklightSM *sm) {
    if (!sm->keyDown || sm->longFired) return -1;
    sm->longFired = YES;
    if (!sm->on) {
        sm->on = YES;
        sm->savedLevel = 1;
        return 1;
    }
    sm->savedLevel = (sm->savedLevel >= 3) ? 1 : sm->savedLevel + 1;
    return (int)sm->savedLevel;
}

static int smOnHoldStep(BacklightSM *sm) {
    if (!sm->keyDown || !sm->longFired) return -1;
    sm->on = YES;
    sm->savedLevel = (sm->savedLevel >= 3) ? 1 : sm->savedLevel + 1;
    return (int)sm->savedLevel;
}

#endif
