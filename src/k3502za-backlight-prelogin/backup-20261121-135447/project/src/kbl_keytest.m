// kbl_keytest — print raw key events for 15 s (diagnose what Fn+F7 delivers).
//
// Run as root: sudo build/kbl_keytest [seconds]
// Then press Fn+F7 a few times. Expected outcomes:
//   - "key down/up code=98"        -> PS2 path, F7 keycode (full support)
//   - "media key N down/up"        -> PS2 path, special key (full support)
//   - nothing at all               -> firmware sends no PS2 events; use the
//                                    ACPI path instead: sudo build/kblctl events
#import <AppKit/AppKit.h>
#import <CoreGraphics/CoreGraphics.h>
#import <stdio.h>
#import <stdlib.h>

static CGEventRef tapCallback(CGEventTapProxy proxy, CGEventType type,
                              CGEventRef event, void *userInfo) {
    (void)proxy; (void)userInfo;
    if (type == kCGEventTapDisabledByTimeout) {
        fprintf(stderr, "tap disabled by timeout\n");
        return NULL;
    }
    if (type == kCGEventKeyDown || type == kCGEventKeyUp) {
        int64_t code = CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode);
        int64_t repeat = CGEventGetIntegerValueField(event, kCGKeyboardEventAutorepeat);
        printf("key %s code=%lld%s\n", type == kCGEventKeyDown ? "down" : "up",
               code, repeat ? " (autorepeat)" : "");
        fflush(stdout);
    } else if (type == NX_SYSDEFINED) {
        NSEvent *ev = [NSEvent eventWithCGEvent:event];
        int64_t d1 = ev.data1;
        printf("special subtype=%d data1=0x%llX keyType=%lld state=0x%llX\n",
               ev.subtype, d1, (d1 & 0xFFFF0000) >> 16, d1 & 0xFFFF);
        fflush(stdout);
    }
    return NULL;
}

int main(int argc, char **argv) {
    double seconds = 15.0;
    if (argc > 1) seconds = atof(argv[1]);
    if (seconds < 2) seconds = 2;

    @autoreleasepool {
        CGEventMask mask = CGEventMaskBit(kCGEventKeyDown) |
                           CGEventMaskBit(kCGEventKeyUp) |
                           CGEventMaskBit(NX_SYSDEFINED);
        CFMachPortRef tap = CGEventTapCreate(kCGSessionEventTap,
            kCGHeadInsertEventTap, kCGEventTapOptionListenOnly, mask,
            &tapCallback, NULL);
        if (!tap) {
            fprintf(stderr, "CGEventTapCreate failed (run as root)\n");
            return 1;
        }
        CFRunLoopSourceRef source =
            CFMachPortCreateRunLoopSource(kCFAllocatorDefault, tap, 0);
        CFRunLoopAddSource(CFRunLoopGetCurrent(), source, kCFRunLoopCommonModes);
        CGEventTapEnable(tap, true);
        printf("Listening for %.0f s — press Fn+F7 a few times ...\n", seconds);
        fflush(stdout);
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,
                       (int64_t)(seconds * NSEC_PER_SEC)),
                       dispatch_get_main_queue(), ^{
            CFRunLoopStop(CFRunLoopGetCurrent());
        });
        CFRunLoopRun();
        printf("done\n");
    }
    return 0;
}
