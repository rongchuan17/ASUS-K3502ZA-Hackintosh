// kbl_helper — Root LaunchDaemon for K3502ZA keyboard backlight control.
//
// Runs as true uid 0 (/Library/LaunchDaemons/org.local.asus.k3502za-backlight-helper.plist)
// so IORegistryEntrySetCFProperties passes K3502ZABacklight.kext's
// kIOClientPrivilegeAdministrator check.
//
// Exposes a local Unix domain socket (/var/run/k3502za-backlight.sock,
// mode 0660 root:admin) accepting single-line commands:
//   STATUS       -> OK kext=<0|1> level=<0..3> raw=0x<8hex> on=<0|1> saved=<1..3>
//   SET <0..3>   -> OK kext=1 level=<0..3> raw=0x<8hex> on=<0|1> saved=<1..3>
//                   or ERR no-kext / ERR bad-arg / ERR io=0x<hex>
//
// Power management:
//   - System sleep (IORegisterForSystemPower): turns backlight off on
//     kIOMessageSystemWillSleep (remembering prior on/level state) and restores
//     it on kIOMessageSystemHasPoweredOn. Always calls IOAllowPowerChange.
//   - Display sleep (IODisplayWrangler interest notification): turns backlight
//     off when display actually powers off (CurrentPowerState <= 1, ignoring
//     mere dim state 3) and restores it when the display wakes.
//   - Never initiates sleep, reboot, or display state changes.
#import <CoreFoundation/CoreFoundation.h>
#import <IOKit/IOKitLib.h>
#import <IOKit/IOMessage.h>
#import <IOKit/pwr_mgt/IOPMLib.h>
#import <dispatch/dispatch.h>
#import <os/log.h>

#include <errno.h>
#include <grp.h>
#include <pwd.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>
#include <mach/mach_time.h>
#include "kbl_hotkey_events.h"
#include "kbl_hotkey_state.h"

#define APP_ID CFSTR("org.local.asus.k3502za-backlight")
#define SERVICE_NAME "K3502ZABacklight"
#define DEFAULT_SOCK_PATH "/var/run/k3502za-backlight.sock"

static os_log_t gLog;
static char gSockPath[256] = DEFAULT_SOCK_PATH;
static int gListenFd = -1;
static io_connect_t gRootPort = 0;

static BOOL gBacklightOn = NO;
static uint32_t gSavedLevel = 2; // 1..3
static BOOL gSystemSleeping = NO;
static BOOL gDisplaySleeping = NO;
static BOOL gSuspendedByPower = NO;

static BOOL gDryRun = NO;        // for unit testing without kext/root
static uint32_t gDryLevel = 0;
static io_service_t gHotkeyService = 0;
static io_object_t gHotkeyInterest = 0;
static uint32_t gHotkeySequence = 0;
static BacklightSM gHotkeySM = {.savedLevel = 2};
static CFRunLoopTimerRef gHoldTimer = NULL;
static CFRunLoopTimerRef gStepTimer = NULL;
static uint64_t gPressedNS = 0;
static void clearHotkeyHold(void);
static void readHotkeyEvents(BOOL initial);

static int prefsInt(CFStringRef key, int def) {
    CFTypeRef v = CFPreferencesCopyValue(key, APP_ID, kCFPreferencesAnyUser,
                                         kCFPreferencesCurrentHost);
    int out = def;
    if (v && CFGetTypeID(v) == CFNumberGetTypeID())
        CFNumberGetValue((CFNumberRef)v, kCFNumberSInt32Type, &out);
    if (v) CFRelease(v);
    return out;
}

static void saveLevelPref(uint32_t lv) {
    if (gDryRun || lv < 1 || lv > 3) return;
    int v = (int)lv;
    CFNumberRef n = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &v);
    if (!n) return;
    CFPreferencesSetValue(CFSTR("Level"), n, APP_ID, kCFPreferencesAnyUser,
                          kCFPreferencesCurrentHost);
    CFRelease(n);
    CFPreferencesSynchronize(APP_ID, kCFPreferencesAnyUser,
                             kCFPreferencesCurrentHost);
}

static io_service_t findService(void) {
    if (gDryRun) return 0;
    return IOServiceGetMatchingService(kIOMasterPortDefault,
                                       IOServiceMatching(SERVICE_NAME));
}

static kern_return_t sendKextCommand(io_service_t svc, CFStringRef cmd,
                                     uint32_t lv, BOOL hasLevel) {
    CFMutableDictionaryRef d = CFDictionaryCreateMutable(
        kCFAllocatorDefault, 2, &kCFTypeDictionaryKeyCallBacks,
        &kCFTypeDictionaryValueCallBacks);
    if (!d) return kIOReturnNoMemory;
    CFDictionarySetValue(d, CFSTR("Command"), cmd);
    if (hasLevel) {
        CFNumberRef n = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &lv);
        if (n) {
            CFDictionarySetValue(d, CFSTR("Level"), n);
            CFRelease(n);
        }
    }
    kern_return_t kr = IORegistryEntrySetCFProperties(svc, d);
    CFRelease(d);
    return kr;
}

static BOOL readKextState(io_service_t svc, uint32_t *outLevel, uint32_t *outRaw) {
    *outLevel = 0;
    *outRaw = 0;
    CFTypeRef prop = IORegistryEntryCreateCFProperty(
        svc, CFSTR("BacklightState"), kCFAllocatorDefault, 0);
    if (!prop || CFGetTypeID(prop) != CFDictionaryGetTypeID()) {
        if (prop) CFRelease(prop);
        return NO;
    }
    CFDictionaryRef d = (CFDictionaryRef)prop;
    CFTypeRef v = CFDictionaryGetValue(d, CFSTR("Level"));
    if (v && CFGetTypeID(v) == CFNumberGetTypeID())
        CFNumberGetValue((CFNumberRef)v, kCFNumberSInt32Type, outLevel);
    v = CFDictionaryGetValue(d, CFSTR("RawStatus"));
    if (v && CFGetTypeID(v) == CFNumberGetTypeID())
        CFNumberGetValue((CFNumberRef)v, kCFNumberSInt32Type, outRaw);
    CFRelease(prop);
    return YES;
}

static void syncInitialHardware(void) {
    io_service_t svc = findService();
    if (!svc) {
        os_log_info(gLog, "startup: kext service not loaded yet");
        return;
    }
    if (sendKextCommand(svc, CFSTR("get-status"), 0, NO) == kIOReturnSuccess) {
        uint32_t lv = 0, raw = 0;
        if (readKextState(svc, &lv, &raw)) {
            if (lv >= 1 && lv <= 3) {
                gBacklightOn = YES;
                gSavedLevel = lv;
            } else {
                gBacklightOn = NO;
            }
            os_log_info(gLog, "startup sync: on=%d level=%u raw=0x%08x",
                        gBacklightOn, lv, raw);
        }
    }
    IOObjectRelease(svc);
}

// ---------------------------------------------------------------------------
// Power suspend / resume logic (turns off LED on sleep, restores on wake).
// ---------------------------------------------------------------------------

static int readDisplayPowerState(void) {
    io_service_t w = IOServiceGetMatchingService(kIOMasterPortDefault,
                                                 IOServiceMatching("IODisplayWrangler"));
    if (!w) return -1;
    int state = -1;
    CFTypeRef pm = IORegistryEntryCreateCFProperty(w, CFSTR("IOPowerManagement"),
                                                   kCFAllocatorDefault, 0);
    IOObjectRelease(w);
    if (pm && CFGetTypeID(pm) == CFDictionaryGetTypeID()) {
        CFTypeRef v = CFDictionaryGetValue((CFDictionaryRef)pm, CFSTR("CurrentPowerState"));
        if (!v) v = CFDictionaryGetValue((CFDictionaryRef)pm, CFSTR("DevicePowerState"));
        if (v && CFGetTypeID(v) == CFNumberGetTypeID()) {
            CFNumberGetValue((CFNumberRef)v, kCFNumberSInt32Type, &state);
        }
    }
    if (pm) CFRelease(pm);
    return state;
}

static void suspendBacklightForPower(const char *reason) {
    clearHotkeyHold();
    if (gSuspendedByPower) return;

    if (gDryRun) {
        gSuspendedByPower = YES;
        if (gBacklightOn) gDryLevel = 0;
        os_log_info(gLog, "power suspend (%{public}s, dry): on=%d saved=%u -> dryLevel=%u",
                    reason, gBacklightOn ? 1 : 0, gSavedLevel, gDryLevel);
        return;
    }

    // Snapshot cached kext state in case sudo kblctl changed it directly.
    io_service_t kext = findService();
    if (kext) {
        uint32_t hwLv = 0, hwRaw = 0;
        if (readKextState(kext, &hwLv, &hwRaw)) {
            if (hwLv >= 1 && hwLv <= 3) {
                gBacklightOn = YES;
                gSavedLevel = hwLv;
            } else {
                gBacklightOn = NO;
            }
        }
    }

    gSuspendedByPower = YES;
    if (gBacklightOn && kext) {
        kern_return_t kr = sendKextCommand(kext, CFSTR("set-level"), 0, YES);
        os_log_info(gLog, "power suspend (%{public}s): LED off (remembered level=%u) kr=0x%x",
                    reason, gSavedLevel, kr);
    } else {
        os_log_info(gLog, "power suspend (%{public}s): already off (on=%d)",
                    reason, gBacklightOn ? 1 : 0);
    }
    if (kext) IOObjectRelease(kext);
}

static void applyWakeRestore(const char *reason, BOOL isRetry) {
    if (gSystemSleeping || gDisplaySleeping || gSuspendedByPower) return;
    if (!gBacklightOn) return;

    uint32_t target = (gSavedLevel >= 1 && gSavedLevel <= 3) ? gSavedLevel : 2;
    if (gDryRun) {
        gDryLevel = target;
        os_log_info(gLog, "power resume (%{public}s, dry): restored level=%u", reason, target);
        return;
    }

    io_service_t kext = findService();
    if (!kext) return;

    if (isRetry) {
        uint32_t curLv = 0, raw = 0;
        if (sendKextCommand(kext, CFSTR("get-status"), 0, NO) == kIOReturnSuccess &&
            readKextState(kext, &curLv, &raw) && curLv == target) {
            IOObjectRelease(kext);
            return; // already at target level
        }
    }

    kern_return_t kr = sendKextCommand(kext, CFSTR("set-level"), target, YES);
    IOObjectRelease(kext);
    os_log_info(gLog, "power resume (%{public}s%s): restored level=%u kr=0x%x",
                reason, isRetry ? ", retry" : "", target, kr);
}

static void resumeBacklightFromPower(const char *reason) {
    if (gSystemSleeping || gDisplaySleeping) return;
    if (!gSuspendedByPower) return;

    gSuspendedByPower = NO;
    if (!gBacklightOn) {
        os_log_info(gLog, "power resume (%{public}s): was off before sleep, staying off", reason);
        return;
    }

    applyWakeRestore(reason, NO);

    // Delayed verification in case EC/ACPI was still settling right after wake.
    if (!gDryRun) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.8 * NSEC_PER_SEC)),
                       dispatch_get_main_queue(), ^{
            applyWakeRestore("wake-verify", YES);
        });
    }
}

// ---------------------------------------------------------------------------
// Socket IPC
// ---------------------------------------------------------------------------

static BOOL peerAllowed(int fd) {
    if (gDryRun) return YES;
    uid_t euid = (uid_t)-1;
    gid_t egid = (gid_t)-1;
    if (getpeereid(fd, &euid, &egid) != 0) return NO;
    if (euid == 0) return YES;
    struct group *adm = getgrnam("admin");
    if (!adm) return NO;
    if (egid == adm->gr_gid) return YES;
    struct passwd *pw = getpwuid(euid);
    if (!pw || !pw->pw_name) return NO;
    for (char **m = adm->gr_mem; m && *m; ++m) {
        if (strcmp(*m, pw->pw_name) == 0) return YES;
    }
    return NO;
}

static void handleCommand(const char *line, char *reply, size_t replyCap) {
    if (gDryRun && strcmp(line, "SUSPEND") == 0) {
        gSystemSleeping = YES;
        suspendBacklightForPower("dry-suspend");
        snprintf(reply, replyCap,
                 "OK kext=1 level=%u raw=0x%08x on=%d saved=%u\n",
                 gDryLevel, 0x00340100u | (gDryLevel ? (0x80u | gDryLevel) : 0u),
                 gBacklightOn ? 1 : 0, gSavedLevel);
        return;
    }
    if (gDryRun && strcmp(line, "RESUME") == 0) {
        gSystemSleeping = NO;
        gDisplaySleeping = NO;
        resumeBacklightFromPower("dry-resume");
        snprintf(reply, replyCap,
                 "OK kext=1 level=%u raw=0x%08x on=%d saved=%u\n",
                 gDryLevel, 0x00340100u | (gDryLevel ? (0x80u | gDryLevel) : 0u),
                 gBacklightOn ? 1 : 0, gSavedLevel);
        return;
    }

    if (strcmp(line, "STATUS") == 0) {
        if (gDryRun) {
            snprintf(reply, replyCap,
                     "OK kext=1 level=%u raw=0x%08x on=%d saved=%u\n",
                     gDryLevel, 0x00340100u | (gDryLevel ? (0x80u | gDryLevel) : 0u),
                     gBacklightOn ? 1 : 0, gSavedLevel);
            return;
        }
        io_service_t svc = findService();
        if (!svc) {
            snprintf(reply, replyCap,
                     "OK kext=0 level=0 raw=0x00000000 on=%d saved=%u\n",
                     gBacklightOn ? 1 : 0, gSavedLevel);
            return;
        }
        kern_return_t kr = sendKextCommand(svc, CFSTR("get-status"), 0, NO);
        uint32_t lv = 0, raw = 0;
        BOOL ok = (kr == kIOReturnSuccess) && readKextState(svc, &lv, &raw);
        IOObjectRelease(svc);
        if (!ok) {
            snprintf(reply, replyCap, "ERR io=0x%x\n", kr);
            return;
        }
        if (!gSuspendedByPower) {
            if (lv >= 1 && lv <= 3) {
                gBacklightOn = YES;
                gSavedLevel = lv;
            } else {
                gBacklightOn = NO;
            }
        }
        snprintf(reply, replyCap,
                 "OK kext=1 level=%u raw=0x%08x on=%d saved=%u\n",
                 lv, raw, gBacklightOn ? 1 : 0, gSavedLevel);
        return;
    }

    if (strncmp(line, "SET ", 4) == 0) {
        char *end = NULL;
        long lv = strtol(line + 4, &end, 10);
        if (!end || *end != '\0' || lv < 0 || lv > 3) {
            snprintf(reply, replyCap, "ERR bad-arg\n");
            return;
        }
        gSystemSleeping = NO;
        gDisplaySleeping = NO;
        gSuspendedByPower = NO;

        if (gDryRun) {
            gDryLevel = (uint32_t)lv;
            gBacklightOn = (lv > 0);
            if (lv >= 1) gSavedLevel = (uint32_t)lv;
            snprintf(reply, replyCap,
                     "OK kext=1 level=%u raw=0x%08x on=%d saved=%u\n",
                     gDryLevel, 0x00340100u | (gDryLevel ? (0x80u | gDryLevel) : 0u),
                     gBacklightOn ? 1 : 0, gSavedLevel);
            return;
        }
        io_service_t svc = findService();
        if (!svc) {
            snprintf(reply, replyCap, "ERR no-kext\n");
            return;
        }
        kern_return_t kr = sendKextCommand(svc, CFSTR("set-level"), (uint32_t)lv, YES);
        uint32_t curLv = (uint32_t)lv, raw = 0;
        if (kr == kIOReturnSuccess) readKextState(svc, &curLv, &raw);
        IOObjectRelease(svc);
        if (kr != kIOReturnSuccess) {
            os_log_error(gLog, "set-level %ld failed 0x%x", lv, kr);
            snprintf(reply, replyCap, "ERR io=0x%x\n", kr);
            return;
        }
        gBacklightOn = (lv > 0);
        if (lv >= 1 && lv <= 3) {
            gSavedLevel = (uint32_t)lv;
            saveLevelPref(gSavedLevel);
        }
        os_log_info(gLog, "set-level %ld -> level=%u raw=0x%08x", lv, curLv, raw);
        snprintf(reply, replyCap,
                 "OK kext=1 level=%u raw=0x%08x on=%d saved=%u\n",
                 curLv, raw, gBacklightOn ? 1 : 0, gSavedLevel);
        return;
    }

    snprintf(reply, replyCap, "ERR bad-cmd\n");
}

static void handleClient(int cfd) {
    struct timeval tv = {.tv_sec = 2, .tv_usec = 0};
    setsockopt(cfd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(cfd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));

    if (!peerAllowed(cfd)) {
        const char *msg = "ERR forbidden\n";
        (void)write(cfd, msg, strlen(msg));
        close(cfd);
        return;
    }

    char buf[128];
    ssize_t n = read(cfd, buf, sizeof(buf) - 1);
    if (n <= 0) {
        close(cfd);
        return;
    }
    buf[n] = '\0';
    while (n > 0 && (buf[n - 1] == '\n' || buf[n - 1] == '\r' || buf[n - 1] == ' '))
        buf[--n] = '\0';

    char reply[160];
    handleCommand(buf, reply, sizeof(reply));
    if (strncmp(reply, "OK ", 3) == 0) {
        size_t length = strcspn(reply, "\n");
        snprintf(reply + length, sizeof(reply) - length, " keys=%d\n", gHotkeyService != 0);
    }
    (void)write(cfd, reply, strlen(reply));
    close(cfd);
}

// F6 is captured by the PS/2 driver notification consumer before loginwindow.
static uint64_t uptimeNS(void) {
    static mach_timebase_info_data_t timebase;
    if (timebase.denom == 0) mach_timebase_info(&timebase);
    return (uint64_t)((__uint128_t)mach_absolute_time() * timebase.numer / timebase.denom);
}

static void cancelHotkeyTimer(CFRunLoopTimerRef *timer) {
    if (*timer) {
        CFRunLoopTimerInvalidate(*timer);
        CFRelease(*timer);
        *timer = NULL;
    }
}

static void clearHotkeyHold(void) {
    cancelHotkeyTimer(&gHoldTimer);
    cancelHotkeyTimer(&gStepTimer);
    gHotkeySM.keyDown = NO;
    gHotkeySM.longFired = NO;
    gPressedNS = 0;
}

static void applyHotkeyLevel(int level) {
    if (level < 0) return;
    char command[16], reply[160];
    snprintf(command, sizeof(command), "SET %d", level);
    handleCommand(command, reply, sizeof(reply));
    if (strncmp(reply, "OK ", 3) != 0) {
        clearHotkeyHold();
        os_log_error(gLog, "system F6 action failed: %{public}s", reply);
    }
}

static void hotkeyStep(CFRunLoopTimerRef timer, void *context) {
    (void)timer; (void)context;
    if (!gDryRun && gHotkeyService) readHotkeyEvents(NO);
    if (gSystemSleeping || gDisplaySleeping) {
        clearHotkeyHold();
        return;
    }
    applyHotkeyLevel(smOnHoldStep(&gHotkeySM));
}

static void hotkeyHold(CFRunLoopTimerRef timer, void *context) {
    (void)timer; (void)context;
    if (!gDryRun && gHotkeyService) readHotkeyEvents(NO);
    cancelHotkeyTimer(&gHoldTimer);
    if (!gHotkeySM.keyDown) return;
    if (gSystemSleeping || gDisplaySleeping) {
        clearHotkeyHold();
        return;
    }
    applyHotkeyLevel(smOnHoldStart(&gHotkeySM));
    if (!gHotkeySM.keyDown) return;
    CFRunLoopTimerContext timerContext = {0};
    gStepTimer = CFRunLoopTimerCreate(NULL, CFAbsoluteTimeGetCurrent() + 0.4, 0.4,
                                    0, 0, hotkeyStep, &timerContext);
    if (gStepTimer) CFRunLoopAddTimer(CFRunLoopGetMain(), gStepTimer, kCFRunLoopCommonModes);
}

static void processHotkeyEvent(const KBLHotkeyEvent *event) {
    uint64_t now = uptimeNS();
    if (gSystemSleeping || gDisplaySleeping || event->timeNS > now ||
        now - event->timeNS > 2 * NSEC_PER_SEC) {
        clearHotkeyHold();
        return;
    }
    if (event->down) {
        if (gHotkeySM.keyDown) return;
        gHotkeySM.on = gBacklightOn;
        gHotkeySM.savedLevel = gSavedLevel;
        gHotkeySM.keyDown = YES;
        gHotkeySM.longFired = NO;
        gPressedNS = event->timeNS;
        double delay = 0.45 - (double)(now - event->timeNS) / NSEC_PER_SEC;
        if (delay < 0) delay = 0;
        CFRunLoopTimerContext context = {0};
        gHoldTimer = CFRunLoopTimerCreate(NULL, CFAbsoluteTimeGetCurrent() + delay,
                                        0, 0, 0, hotkeyHold, &context);
        if (gHoldTimer) CFRunLoopAddTimer(CFRunLoopGetMain(), gHoldTimer, kCFRunLoopCommonModes);
    } else {
        cancelHotkeyTimer(&gHoldTimer);
        cancelHotkeyTimer(&gStepTimer);
        if (gHotkeySM.keyDown && event->timeNS >= gPressedNS &&
            event->timeNS - gPressedNS >= 450 * NSEC_PER_MSEC && !gHotkeySM.longFired) {
            applyHotkeyLevel(smOnHoldStart(&gHotkeySM));
        }
        applyHotkeyLevel(smOnTapRelease(&gHotkeySM));
        gPressedNS = 0;
    }
}

static void readHotkeyEvents(BOOL initial) {
    CFTypeRef property = IORegistryEntryCreateCFProperty(
        gHotkeyService, CFSTR("F6Events"), kCFAllocatorDefault, 0);
    if (!property) return;
    KBLHotkeyEvents events;
    BOOL valid = CFGetTypeID(property) == CFDataGetTypeID() &&
        CFDataGetLength(property) == sizeof(events);
    if (valid) memcpy(&events, CFDataGetBytePtr(property), sizeof(events));
    CFRelease(property);
    if (!valid) return;
    uint32_t pending = events.sequence - gHotkeySequence;
    if (initial || pending > events.count || events.count > KBL_HOTKEY_RING_SIZE) {
        gHotkeySequence = events.sequence;
        clearHotkeyHold();
        return;
    }
    while (pending--) {
        uint32_t sequence = ++gHotkeySequence;
        KBLHotkeyEvent *event = &events.events[(sequence - 1U) % KBL_HOTKEY_RING_SIZE];
        if (event->sequence == sequence) processHotkeyEvent(event);
        else clearHotkeyHold();
    }
}

static void hotkeyChanged(void *context, io_service_t service, natural_t message, void *argument) {
    (void)context; (void)service; (void)argument;
    if (message == kIOMessageServicePropertyChange) readHotkeyEvents(NO);
    else if (message == kIOMessageServiceIsTerminated) {
        clearHotkeyHold();
        IOObjectRelease(gHotkeyInterest);
        IOObjectRelease(gHotkeyService);
        gHotkeyInterest = 0;
        gHotkeyService = 0;
    }
}

static void hotkeyMatched(void *context, io_iterator_t iterator) {
    IONotificationPortRef port = context;
    io_service_t service;
    while ((service = IOIteratorNext(iterator))) {
        CFTypeRef ready = IORegistryEntryCreateCFProperty(
            service, CFSTR("F6HotkeyReady"), kCFAllocatorDefault, 0);
        BOOL available = ready && CFEqual(ready, kCFBooleanTrue);
        if (ready) CFRelease(ready);
        if (!available || gHotkeyService) {
            IOObjectRelease(service);
            continue;
        }
        gHotkeyService = service;
        readHotkeyEvents(YES);
        kern_return_t result = IOServiceAddInterestNotification(
            port, service, kIOGeneralInterest, hotkeyChanged, NULL, &gHotkeyInterest);
        if (result != kIOReturnSuccess) {
            IOObjectRelease(gHotkeyService);
            gHotkeyService = 0;
        }
        os_log_info(gLog, "system F6 notification subscription: 0x%x", result);
    }
}

// ---------------------------------------------------------------------------
// IOKit system & display power callbacks
// ---------------------------------------------------------------------------

static void powerCallback(void *refcon, io_service_t svc, natural_t msgType,
                          void *msgArg) {
    (void)refcon; (void)svc;
    switch (msgType) {
        case kIOMessageCanSystemSleep:
            if (gRootPort) IOAllowPowerChange(gRootPort, (long)msgArg);
            break;

        case kIOMessageSystemWillSleep:
            gSystemSleeping = YES;
            suspendBacklightForPower("system-sleep");
            if (gRootPort) IOAllowPowerChange(gRootPort, (long)msgArg);
            break;

        case kIOMessageSystemWillPowerOn:
            os_log_info(gLog, "system will power on");
            break;

        case kIOMessageSystemHasPoweredOn: {
            gSystemSleeping = NO;
            int dstate = readDisplayPowerState();
            if (dstate >= 2 || dstate < 0) {
                gDisplaySleeping = NO;
            }
            resumeBacklightFromPower("system-wake");
            break;
        }

        default:
            break;
    }
}

static void displayPowerCallback(void *refcon, io_service_t svc,
                                 natural_t msgType, void *msgArg) {
    (void)refcon; (void)svc; (void)msgArg;
    if (msgType == kIOMessageDeviceWillPowerOff) {
        // IODisplayWrangler also fires WillPowerOff when dimming (state 4 -> 3).
        // Check shortly after to distinguish true display-off (state <= 1) from dim.
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.2 * NSEC_PER_SEC)),
                       dispatch_get_main_queue(), ^{
            int dstate = readDisplayPowerState();
            if (dstate >= 0 && dstate <= 1) {
                gDisplaySleeping = YES;
                suspendBacklightForPower("display-sleep");
            }
        });
    } else if (msgType == kIOMessageDeviceHasPoweredOn) {
        int dstate = readDisplayPowerState();
        if (dstate >= 2 || dstate < 0) {
            gDisplaySleeping = NO;
            resumeBacklightFromPower("display-wake");
        }
    }
}

static int openListenSocket(const char *path) {
    unlink(path);
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) return -1;
    struct sockaddr_un addr;
    memset(&addr, 0, sizeof(addr));
    addr.sun_family = AF_UNIX;
    if (strlen(path) >= sizeof(addr.sun_path)) {
        close(fd);
        return -1;
    }
    strncpy(addr.sun_path, path, sizeof(addr.sun_path) - 1);
    mode_t oldMask = umask(0117);
    int rc = bind(fd, (struct sockaddr *)&addr, sizeof(addr));
    umask(oldMask);
    if (rc != 0) {
        close(fd);
        return -1;
    }
    if (!gDryRun) {
        struct group *adm = getgrnam("admin");
        if (adm) (void)chown(path, 0, adm->gr_gid);
        (void)chmod(path, 0660);
    } else {
        (void)chmod(path, 0600);
    }
    if (listen(fd, 16) != 0) {
        close(fd);
        unlink(path);
        return -1;
    }
    return fd;
}

int main(int argc, char **argv) {
    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--socket") == 0 && i + 1 < argc) {
            strncpy(gSockPath, argv[++i], sizeof(gSockPath) - 1);
        } else if (strcmp(argv[i], "--dry-run") == 0) {
            gDryRun = YES;
        }
    }

    signal(SIGPIPE, SIG_IGN);
    gLog = os_log_create("org.local.asus.k3502za-backlight", "helper");

    int saved = prefsInt(CFSTR("Level"), 2);
    if (saved >= 1 && saved <= 3) gSavedLevel = (uint32_t)saved;

    gListenFd = openListenSocket(gSockPath);
    if (gListenFd < 0) {
        os_log_error(gLog, "failed to bind socket %s: %{errno}d", gSockPath, errno);
        fprintf(stderr, "kbl_helper: failed to bind %s: %s\n", gSockPath, strerror(errno));
        return 1;
    }

    syncInitialHardware();

    IONotificationPortRef hotkeyPort = NULL;
    io_iterator_t hotkeyIterator = 0;
    if (!gDryRun) {
        hotkeyPort = IONotificationPortCreate(kIOMasterPortDefault);
        if (hotkeyPort) {
            CFRunLoopAddSource(CFRunLoopGetMain(), IONotificationPortGetRunLoopSource(hotkeyPort),
                               kCFRunLoopCommonModes);
            if (IOServiceAddMatchingNotification(hotkeyPort, kIOFirstMatchNotification,
                    IOServiceMatching(SERVICE_NAME), hotkeyMatched, hotkeyPort,
                    &hotkeyIterator) == kIOReturnSuccess) hotkeyMatched(hotkeyPort, hotkeyIterator);
        }
    }

    dispatch_queue_t q = dispatch_get_main_queue();
    dispatch_source_t acceptSrc = dispatch_source_create(
        DISPATCH_SOURCE_TYPE_READ, (uintptr_t)gListenFd, 0, q);
    dispatch_source_set_event_handler(acceptSrc, ^{
        int cfd = accept(gListenFd, NULL, NULL);
        if (cfd >= 0) handleClient(cfd);
    });
    dispatch_resume(acceptSrc);

    // Power & display sleep/wake notifications (only when running for real).
    // NOTE: IORegisterForSystemPower allocates and outputs notifyPort; its
    // RunLoop source MUST be added AFTER IORegisterForSystemPower returns!
    IONotificationPortRef notifyPort = NULL;
    io_object_t notifier = 0;
    io_object_t displayNotifier = 0;
    if (!gDryRun) {
        gRootPort = IORegisterForSystemPower(NULL, &notifyPort, &powerCallback, &notifier);
        if (gRootPort && notifyPort) {
            CFRunLoopAddSource(CFRunLoopGetCurrent(),
                               IONotificationPortGetRunLoopSource(notifyPort),
                               kCFRunLoopCommonModes);

            io_service_t wrangler = IOServiceGetMatchingService(
                kIOMasterPortDefault, IOServiceMatching("IODisplayWrangler"));
            if (wrangler) {
                IOServiceAddInterestNotification(notifyPort, wrangler, kIOGeneralInterest,
                                                 &displayPowerCallback, NULL, &displayNotifier);
                IOObjectRelease(wrangler);
            }
        }
    }

    signal(SIGTERM, SIG_IGN);
    signal(SIGINT, SIG_IGN);
    dispatch_source_t sigTerm = dispatch_source_create(DISPATCH_SOURCE_TYPE_SIGNAL, SIGTERM, 0, q);
    dispatch_source_set_event_handler(sigTerm, ^{ CFRunLoopStop(CFRunLoopGetCurrent()); });
    dispatch_resume(sigTerm);
    dispatch_source_t sigInt = dispatch_source_create(DISPATCH_SOURCE_TYPE_SIGNAL, SIGINT, 0, q);
    dispatch_source_set_event_handler(sigInt, ^{ CFRunLoopStop(CFRunLoopGetCurrent()); });
    dispatch_resume(sigInt);

    os_log_info(gLog, "started: uid=%u sock=%s saved=%u rootPort=0x%x dispNotif=0x%x dryRun=%d",
                (unsigned)geteuid(), gSockPath, gSavedLevel, gRootPort, displayNotifier,
                gDryRun ? 1 : 0);
    CFRunLoopRun();

    clearHotkeyHold();
    if (gHotkeyInterest) IOObjectRelease(gHotkeyInterest);
    if (gHotkeyService) IOObjectRelease(gHotkeyService);
    if (hotkeyIterator) IOObjectRelease(hotkeyIterator);
    if (hotkeyPort) IONotificationPortDestroy(hotkeyPort);
    unlink(gSockPath);
    if (gListenFd >= 0) close(gListenFd);
    os_log_info(gLog, "stopped");
    return 0;
}
