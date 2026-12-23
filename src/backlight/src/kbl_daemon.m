// kbl_daemon — Fn+F7 backlight toggle / hold-to-brighten for K3502ZA.
//
// Behavior (spec):
//   - Tap Fn+F7 (F7 key): backlight off -> on (saved level, default mid);
//     on -> off.
//   - Hold Fn+F7 while on: brightness ramps low -> mid -> high -> low ...
//     (hold while off: turns on at low, then ramps).
//
// Key capture, in priority order:
//   1. PS2 path: VoodooPS2Keyboard delivers F7 (keycode 98) down/up. This
//      supports long-press. Also accepted (deduped): NX_KEYTYPE_REWIND,
//      ILLUMINATION_TOGGLE, VIDEO_MIRROR, ILLUMINATION_UP/DOWN as fallbacks.
//   2. ACPI path: the kext records ATK notifications (Fn+F7 = code 0x35 on
//      ASUS). Single press events only -> tap toggles; long press is not
//      possible when only this path exists. F7 events win when both arrive.
//
// Runs as a root LaunchDaemon. CGEventTap by a root process normally needs
// no TCC grant; if no keys arrive, add this binary in System Settings >
// Privacy & Security > Accessibility/Input Monitoring.
#import <AppKit/AppKit.h>
#import <CoreGraphics/CoreGraphics.h>
#import <IOKit/IOKitLib.h>
#import <IOKit/IOMessage.h>
#import <IOKit/pwr_mgt/IOPMLib.h>
#import <os/log.h>
#import <dispatch/dispatch.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define APP_ID CFSTR("org.local.asus.k3502za-backlight")
#define SERVICE_NAME "K3502ZABacklight"
#define KVK_F7 98

// ATK hotkey codes accepted as "the F7 key" (only the primary is acted on;
// everything is logged so the real code can be pinned down on-machine).
#define ATK_KEYCODE_DEFAULT 0x35

typedef enum {
    NX_KEYTYPE_VIDMIRROR = 15,
    NX_KEYTYPE_REWIND = 20,
    NX_KEYTYPE_ILLUMINATION_UP = 21,
    NX_KEYTYPE_ILLUMINATION_DOWN = 22,
    NX_KEYTYPE_ILLUMINATION_TOGGLE = 23,
} MediaKey;

static os_log_t logh;
static io_service_t service = 0;

// Tunables (persisted in /Library/Preferences, any user).
static double HoldStart = 0.5;    // hold past this = long press begins
static double StepInterval = 0.4; // brightness step while holding
static uint32_t AtkKeyCode = ATK_KEYCODE_DEFAULT;

// State.
static BOOL backlightOn = NO;
static uint32_t level = 2;          // 1..3
static BOOL f7Down = NO;
static double f7DownAt = 0;
static double lastF7At = 0;         // any F7 down/up
static double atkDueAt = 0;         // pending ATK tap processing
static double suppressF7Until = 0;  // ignore F7 until (post-ATK-toggle guard)
static BOOL longFired = NO;

static CFRunLoopTimerRef stepTimer = NULL;
static CFRunLoopTimerRef tapTimer = NULL;
static CFRunLoopTimerRef pollTimer = NULL;

static double now(void) { return CFAbsoluteTimeGetCurrent(); }

// ---------------------------------------------------------------------------
// Kext access (admin setProperties pattern; daemon runs as root).
// ---------------------------------------------------------------------------

static io_service_t findService(void) {
    return IOServiceGetMatchingService(kIOMasterPortDefault,
                                       IOServiceMatching(SERVICE_NAME));
}

static kern_return_t setLevelViaKext(uint32_t lv) {
    if (!service) return kIOReturnNotAttached;
    CFNumberRef n = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &lv);
    const void *keys[2] = {CFSTR("Command"), CFSTR("Level")};
    const void *vals[2] = {CFSTR("set-level"), n};
    CFDictionaryRef d = CFDictionaryCreate(kCFAllocatorDefault, keys, vals, 2,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    CFRelease(n);
    kern_return_t kr = IORegistryEntrySetCFProperties(service, d);
    CFRelease(d);
    return kr;
}

static void applyLevel(uint32_t lv) {
    kern_return_t kr = setLevelViaKext(lv);
    if (kr == kIOReturnSuccess)
        os_log_info(logh, "applied level %u", lv);
    else
        os_log_error(logh, "set-level %u failed 0x%x", lv, kr);
}

static void saveLevel(void) {
    int v = (int)level;
    CFNumberRef n = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &v);
    CFPreferencesSetAppValue(CFSTR("Level"), n, APP_ID);
    CFRelease(n);
    CFPreferencesAppSynchronize(APP_ID);
}

static int prefsInt(CFStringRef key, int def) {
    CFTypeRef v = CFPreferencesCopyAppValue(key, APP_ID);
    int out = def;
    if (v && CFGetTypeID(v) == CFNumberGetTypeID())
        CFNumberGetValue((CFNumberRef)v, kCFNumberSInt32Type, &out);
    if (v) CFRelease(v);
    return out;
}

static double prefsDouble(CFStringRef key, double def) {
    CFTypeRef v = CFPreferencesCopyAppValue(key, APP_ID);
    double out = def;
    if (v && CFGetTypeID(v) == CFNumberGetTypeID())
        CFNumberGetValue((CFNumberRef)v, kCFNumberDoubleType, &out);
    if (v) CFRelease(v);
    return out;
}

// ---------------------------------------------------------------------------
// Toggle / long-press state machine.
// ---------------------------------------------------------------------------

static void cancelTimer(CFRunLoopTimerRef *t) {
    if (*t) {
        CFRunLoopTimerInvalidate(*t);
        CFRelease(*t);
        *t = NULL;
    }
}

static void toggle(void) {
    if (backlightOn) {
        backlightOn = NO;
        applyLevel(0);
        os_log_info(logh, "toggle: off");
    } else {
        backlightOn = YES;
        applyLevel(level);
        os_log_info(logh, "toggle: on, level %u", level);
    }
}

static void stepUp(void) {
    level = (level >= 3) ? 1 : level + 1;
    applyLevel(level);
    saveLevel();
    os_log_info(logh, "step: level %u", level);
}

static void stepTimerFired(CFRunLoopTimerRef timer, void *info) {
    (void)timer; (void)info;
    if (!f7Down) return;
    stepUp();
}

static void startStepping(void) {
    CFRunLoopTimerContext ctx = {0};
    stepTimer = CFRunLoopTimerCreate(kCFAllocatorDefault,
        CFAbsoluteTimeGetCurrent() + StepInterval, StepInterval, 0, 0,
        &stepTimerFired, &ctx);
    CFRunLoopAddTimer(CFRunLoopGetCurrent(), stepTimer, kCFRunLoopCommonModes);
}

static void tapTimerFired(CFRunLoopTimerRef timer, void *info) {
    (void)timer; (void)info;
    cancelTimer(&tapTimer);
    if (!f7Down || longFired) return;
    longFired = YES;
    os_log_info(logh, "long press begins");
    if (!backlightOn) {
        backlightOn = YES;
        level = 1;
        applyLevel(level);
        saveLevel();
    } else {
        stepUp();
    }
    startStepping();
}

static void f7DownEvent(void) {
    if (now() < suppressF7Until) {
        os_log_info(logh, "F7 down ignored (post-ATK guard)");
        return;
    }
    if (f7Down) return; // ignore auto-repeat
    f7Down = YES;
    f7DownAt = now();
    lastF7At = f7DownAt;
    longFired = NO;
    atkDueAt = 0; // the key path owns this press
    cancelTimer(&stepTimer);
    CFRunLoopTimerContext ctx = {0};
    tapTimer = CFRunLoopTimerCreate(kCFAllocatorDefault,
        CFAbsoluteTimeGetCurrent() + HoldStart, 0, 0, 0, &tapTimerFired, &ctx);
    CFRunLoopAddTimer(CFRunLoopGetCurrent(), tapTimer, kCFRunLoopCommonModes);
}

static void f7UpEvent(void) {
    if (!f7Down) return;
    f7Down = NO;
    lastF7At = now();
    cancelTimer(&tapTimer);
    if (longFired) {
        longFired = NO;
        cancelTimer(&stepTimer);
        os_log_info(logh, "long press ends, level %u", level);
    } else {
        toggle();
    }
}

// ATK (ACPI) notification of the Fn+F7 key. Single-shot: only a tap.
static void atkPress(void) {
    if (f7Down || now() - lastF7At < 1.0) return; // F7 path owns it
    atkDueAt = now() + 0.6;
    os_log_info(logh, "ATK press candidate, processing at +0.6s");
}

static void processAtkDue(void) {
    if (!atkDueAt || now() < atkDueAt) return;
    atkDueAt = 0;
    if (f7Down || now() - lastF7At < 1.0) {
        os_log_info(logh, "ATK press dropped (F7 path saw it)");
        return;
    }
    suppressF7Until = now() + 1.2;
    toggle();
    os_log_info(logh, "ATK-only tap toggle");
}

// ---------------------------------------------------------------------------
// Event tap.
// ---------------------------------------------------------------------------

static CGEventRef tapCallback(CGEventTapProxy proxy, CGEventType type,
                              CGEventRef event, void *userInfo) {
    (void)proxy; (void)userInfo;
    if (type == kCGEventTapDisabledByTimeout || type == kCGEventTapDisabledByUserInput) {
        os_log_error(logh, "event tap disabled (0x%x)", type);
        return NULL;
    }
    if (type == kCGEventKeyDown || type == kCGEventKeyUp) {
        if (CGEventGetIntegerValueField(event, kCGKeyboardEventAutorepeat)) return NULL;
        int64_t code = CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode);
        if (code >= 96 && code <= 111) // F1..F16 range
            os_log_info(logh, "F-key code=%lld %s", code,
                        type == kCGEventKeyDown ? "down" : "up");
        if (code == KVK_F7) {
            if (type == kCGEventKeyDown) f7DownEvent();
            else f7UpEvent();
        }
        return NULL;
    }
    if (type == NX_SYSDEFINED) {
        NSEvent *ev = [NSEvent eventWithCGEvent:event];
        if (ev.subtype == 8) { // NX_SUBTYPE_AUX_CONTROL_BUTTONS
            int64_t d1 = ev.data1;
            int64_t hi = (d1 & 0xFFFF0000) >> 16; // usually the key type
            int64_t lo = d1 & 0x0000FFFF;         // usually key state
            // hidutil remaps can deliver the consumer usage in either half
            // depending on the IOHIDSystem translation; accept both.
            BOOL hiIsKey = hi == NX_KEYTYPE_REWIND ||
                           hi == NX_KEYTYPE_ILLUMINATION_TOGGLE ||
                           hi == NX_KEYTYPE_ILLUMINATION_UP ||
                           hi == NX_KEYTYPE_ILLUMINATION_DOWN ||
                           hi == NX_KEYTYPE_VIDMIRROR ||
                           hi == 0x35;   // kHIDUsage_Csmr_Illumination
            BOOL loIsKey = lo == 0x35;
            // down = 0x0A in the state byte, up = 0x0B (whichever half is
            // not the key type carries the state)
            BOOL isDown = hiIsKey ? (((lo & 0xFF00) >> 8) == 0x0A)
                                  : (((hi & 0xFF00) >> 8) == 0x0A);
            if (hiIsKey || loIsKey) {
                os_log_info(logh, "special key type=0x%llX state=0x%llX %s",
                            hi, lo, isDown ? "down" : "up");
                if (isDown) f7DownEvent(); else f7UpEvent();
            } else {
                os_log_info(logh, "unhandled special type=0x%llX state=0x%llX",
                            hi, lo);
            }
        } else {
            os_log_info(logh, "special other subtype=%d data1=0x%llX",
                        (int)ev.subtype, (unsigned long long)ev.data1);
        }
        return NULL;
    }
    return NULL;
}

// ---------------------------------------------------------------------------
// Poll timer: kext reconnect, ATK events, startup state sync.
// ---------------------------------------------------------------------------

static uint32_t lastAtkSeq = 0;
static BOOL synced = NO;

static uint32_t serviceU32(CFStringRef key, uint32_t def) {
    CFTypeRef v = IORegistryEntryCreateCFProperty(service, key, kCFAllocatorDefault, 0);
    uint32_t out = def;
    if (v && CFGetTypeID(v) == CFNumberGetTypeID())
        CFNumberGetValue((CFNumberRef)v, kCFNumberSInt32Type, &out);
    if (v) CFRelease(v);
    return out;
}

static void syncFromHardware(void) {
    CFTypeRef prop = IORegistryEntryCreateCFProperty(service, CFSTR("BacklightState"),
                                                     kCFAllocatorDefault, 0);
    if (!prop || CFGetTypeID(prop) != CFDictionaryGetTypeID()) {
        if (prop) CFRelease(prop);
        return;
    }
    CFDictionaryRef d = (CFDictionaryRef)prop;
    CFTypeRef v = CFDictionaryGetValue(d, CFSTR("Level"));
    uint32_t hw = 0;
    if (v && CFGetTypeID(v) == CFNumberGetTypeID())
        CFNumberGetValue((CFNumberRef)v, kCFNumberSInt32Type, &hw);
    CFRelease(prop);
    if (hw >= 1 && hw <= 3) {
        backlightOn = YES;
        level = hw;
    } else {
        backlightOn = NO;
    }
    os_log_info(logh, "startup sync: on=%d level=%u", backlightOn, level);
}

static void pollTick(CFRunLoopTimerRef timer, void *info) {
    (void)timer; (void)info;
    if (!service) {
        service = findService();
        if (service) {
            os_log_info(logh, "kext service connected");
            lastAtkSeq = serviceU32(CFSTR("AtkEventSeq"), 0);
            if (!synced) {
                syncFromHardware();
                synced = YES;
            }
        }
        processAtkDue();
        return;
    }
    if (IOObjectGetKernelRetainCount(service) == 0) {
        IOObjectRelease(service);
        service = 0;
        os_log_error(logh, "kext service gone, will retry");
        processAtkDue();
        return;
    }
    uint32_t seq = serviceU32(CFSTR("AtkEventSeq"), lastAtkSeq);
    if (seq != lastAtkSeq) {
        lastAtkSeq = seq;
        uint32_t code = serviceU32(CFSTR("AtkEventCode"), 0xFFFFFFFFu);
        os_log_info(logh, "ATK event code 0x%02X", code);
        if (code == AtkKeyCode) atkPress();
    }
    processAtkDue();
}

// ---------------------------------------------------------------------------
// Power management: re-apply the level on wake.
// ---------------------------------------------------------------------------

static void powerCallback(void *refcon, io_service_t svc, natural_t msgType,
                          void *msgArg) {
    (void)refcon; (void)svc; (void)msgArg;
    if (msgType == kIOMessageSystemHasPoweredOn) {
        os_log_info(logh, "wake: re-applying %s",
                    backlightOn ? "on" : "off");
        applyLevel(backlightOn ? level : 0);
    }
}

// ---------------------------------------------------------------------------

int main(int argc, char **argv) {
    (void)argc; (void)argv;
    logh = os_log_create("org.local.asus.k3502za-backlight", "daemon");

    level = (uint32_t)prefsInt(CFSTR("Level"), 2);
    if (level < 1 || level > 3) level = 2;
    AtkKeyCode = (uint32_t)prefsInt(CFSTR("AtkKeyCode"), ATK_KEYCODE_DEFAULT);
    HoldStart = prefsDouble(CFSTR("HoldStartMS"), 500.0) / 1000.0;
    StepInterval = prefsDouble(CFSTR("StepMS"), 400.0) / 1000.0;

    @autoreleasepool {
        // Connect to the kext (may appear later; poll timer handles that).
        service = findService();
        if (service) {
            lastAtkSeq = serviceU32(CFSTR("AtkEventSeq"), 0);
            syncFromHardware();
            synced = YES;
        }

        // Event tap (listen only; a root daemon normally needs no TCC grant).
        CGEventMask mask = CGEventMaskBit(kCGEventKeyDown) |
                           CGEventMaskBit(kCGEventKeyUp) |
                           CGEventMaskBit(NX_SYSDEFINED);
        CFMachPortRef tap = CGEventTapCreate(kCGSessionEventTap, kCGHeadInsertEventTap,
            kCGEventTapOptionListenOnly, mask, &tapCallback, NULL);
        if (!tap) {
            os_log_error(logh, "CGEventTapCreate failed (permissions?)");
            return 1;
        }
        CFRunLoopSourceRef source =
            CFMachPortCreateRunLoopSource(kCFAllocatorDefault, tap, 0);
        CFRunLoopAddSource(CFRunLoopGetCurrent(), source, kCFRunLoopCommonModes);
        CGEventTapEnable(tap, true);

        // Poll timer.
        CFRunLoopTimerContext ctx = {0};
        pollTimer = CFRunLoopTimerCreate(kCFAllocatorDefault,
            CFAbsoluteTimeGetCurrent() + 0.3, 0.3, 0, 0, &pollTick, &ctx);
        CFRunLoopAddTimer(CFRunLoopGetCurrent(), pollTimer, kCFRunLoopCommonModes);

        // Power notifications.
        IONotificationPortRef notifyPort = IONotificationPortCreate(kIOMasterPortDefault);
        CFRunLoopAddSource(CFRunLoopGetCurrent(),
            IONotificationPortGetRunLoopSource(notifyPort), kCFRunLoopCommonModes);
        io_object_t notifier = 0;
        IORegisterForSystemPower(NULL, &notifyPort, &powerCallback, &notifier);
        // The notifier object is owned by the notification port; the daemon
        // lives for the whole session, so it is never deregistered.

        // SIGTERM -> clean exit.
        dispatch_source_t sig = dispatch_source_create(DISPATCH_SOURCE_TYPE_SIGNAL,
                                                       SIGTERM, 0, dispatch_get_main_queue());
        dispatch_source_set_event_handler(sig, ^{ CFRunLoopStop(CFRunLoopGetCurrent()); });
        dispatch_resume(sig);

        os_log_info(logh,
            "started: level=%u atkKey=0x%02X hold=%.0fms step=%.0fms",
            level, AtkKeyCode, HoldStart * 1000, StepInterval * 1000);
        CFRunLoopRun();
        os_log_info(logh, "stopping");
    }
    return 0;
}
