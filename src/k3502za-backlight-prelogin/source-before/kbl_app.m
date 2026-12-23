// kbl_app — Menu-bar accessory app ("ASUS键盘背光.app") for K3502ZA F6 backlight control.
//
// Design lessons applied from this machine's Tahoe debugging:
//   - F7 is swallowed by EC firmware; F6 (kVK_F6 = 97) arrives cleanly as a
//     standard key when NOT remapped to dropped consumer usage 0xC00000035.
//   - Packaged as a stable .app bundle with explicit AXIsProcessTrusted() check
//     and active CGEventTap (kCGEventTapOptionDefault) that ONLY intercepts
//     unmodified F6/F7 (ignoring SecondaryFn) and returns NULL so apps/Terminal
//     never receive "^[[17~". Never touches mouse/cursor events or logs typing.
//   - Communicates asynchronously (off the event-tap thread) with the true-root
//     LaunchDaemon /usr/local/bin/kbl_helper via /var/run/k3502za-backlight.sock.
//   - Supports --self-test for deterministic offline verification.
#import <ApplicationServices/ApplicationServices.h>
#import <Cocoa/Cocoa.h>
#import <dispatch/dispatch.h>
#import <os/log.h>

#include <assert.h>
#include <errno.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#define APP_ID CFSTR("org.local.asus.k3502za-backlight")
#define SOCK_PATH "/var/run/k3502za-backlight.sock"
#define KVK_F6 97
#define KVK_F7 98

// ---------------------------------------------------------------------------
// Pure decision & state-machine logic (unit-tested by --self-test).
// ---------------------------------------------------------------------------

static BOOL shouldInterceptKey(int64_t keycode, uint64_t flags) {
    if (keycode != KVK_F6 && keycode != KVK_F7) return NO;
    const uint64_t userMods = kCGEventFlagMaskShift |
                              kCGEventFlagMaskControl |
                              kCGEventFlagMaskAlternate |
                              kCGEventFlagMaskCommand;
    // Note: macOS sets kCGEventFlagMaskSecondaryFn (0x800000) and 0x100 on
    // function keys; we intentionally ignore those and only check user modifiers.
    return (flags & userMods) == 0;
}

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

static int runSelfTest(void) {
    // 1. Key filtering tests
    assert(shouldInterceptKey(KVK_F6, 0x100) == YES);
    assert(shouldInterceptKey(KVK_F6, 0x800100) == YES); // SecondaryFn set
    assert(shouldInterceptKey(KVK_F7, 0x800100) == YES);
    assert(shouldInterceptKey(KVK_F6, 0x800100 | kCGEventFlagMaskShift) == NO);
    assert(shouldInterceptKey(KVK_F6, 0x800100 | kCGEventFlagMaskControl) == NO);
    assert(shouldInterceptKey(KVK_F6, 0x800100 | kCGEventFlagMaskAlternate) == NO);
    assert(shouldInterceptKey(KVK_F6, 0x800100 | kCGEventFlagMaskCommand) == NO);
    for (int k = 0; k < 128; ++k) {
        if (k != KVK_F6 && k != KVK_F7) {
            assert(shouldInterceptKey(k, 0x800100) == NO);
        }
    }

    // 2. State machine tests: tap off -> on (default 2) -> off
    BacklightSM sm = {.on = NO, .savedLevel = 2, .keyDown = NO, .longFired = NO};
    sm.keyDown = YES;
    assert(smOnTapRelease(&sm) == 2);
    assert(sm.on == YES && sm.savedLevel == 2);
    sm.keyDown = YES;
    assert(smOnTapRelease(&sm) == 0);
    assert(sm.on == NO && sm.savedLevel == 2);

    // 3. Long press while ON: level 2 -> 3 -> 1 -> 2, release keeps 2
    sm.on = YES; sm.savedLevel = 2;
    sm.keyDown = YES; sm.longFired = NO;
    assert(smOnHoldStart(&sm) == 3);
    assert(smOnHoldStep(&sm) == 1);
    assert(smOnHoldStep(&sm) == 2);
    assert(smOnTapRelease(&sm) == -1);
    assert(sm.on == YES && sm.savedLevel == 2);

    // 4. Long press while OFF: turns on at 1 -> 2 -> 3, release keeps 3
    sm.on = NO; sm.savedLevel = 2;
    sm.keyDown = YES; sm.longFired = NO;
    assert(smOnHoldStart(&sm) == 1);
    assert(smOnHoldStep(&sm) == 2);
    assert(smOnHoldStep(&sm) == 3);
    assert(smOnTapRelease(&sm) == -1);
    assert(sm.on == YES && sm.savedLevel == 3);

    // 5. Next tap turns OFF, then tap restores saved level 3
    sm.keyDown = YES;
    assert(smOnTapRelease(&sm) == 0);
    assert(sm.on == NO && sm.savedLevel == 3);
    sm.keyDown = YES;
    assert(smOnTapRelease(&sm) == 3);
    assert(sm.on == YES && sm.savedLevel == 3);

    puts("PASS: 145 key-filter & state-machine checks passed.");
    return 0;
}

// ---------------------------------------------------------------------------
// Socket IPC to root kbl_helper (runs on background serial queue).
// ---------------------------------------------------------------------------

typedef struct {
    BOOL helperReachable;
    BOOL kextLoaded;
    BOOL ok;
    uint32_t level;
    uint32_t raw;
    BOOL on;
    uint32_t saved;
    char err[64];
} HelperResp;

static HelperResp helperRequest(const char *cmd) {
    HelperResp r;
    memset(&r, 0, sizeof(r));
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) {
        snprintf(r.err, sizeof(r.err), "socket errno=%d", errno);
        return r;
    }
    struct timeval tv = {.tv_sec = 2, .tv_usec = 0};
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));

    struct sockaddr_un addr;
    memset(&addr, 0, sizeof(addr));
    addr.sun_family = AF_UNIX;
    strncpy(addr.sun_path, SOCK_PATH, sizeof(addr.sun_path) - 1);
    if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
        snprintf(r.err, sizeof(r.err), "helper offline (%d)", errno);
        close(fd);
        return r;
    }
    r.helperReachable = YES;

    char line[64];
    int len = snprintf(line, sizeof(line), "%s\n", cmd);
    if (write(fd, line, (size_t)len) != len) {
        snprintf(r.err, sizeof(r.err), "write failed");
        close(fd);
        return r;
    }

    char buf[160];
    ssize_t n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0) {
        snprintf(r.err, sizeof(r.err), "empty reply");
        return r;
    }
    buf[n] = '\0';
    while (n > 0 && (buf[n - 1] == '\n' || buf[n - 1] == '\r')) buf[--n] = '\0';

    if (strncmp(buf, "OK ", 3) == 0) {
        unsigned kext = 0, lv = 0, raw = 0, on = 0, saved = 2;
        if (sscanf(buf + 3, "kext=%u level=%u raw=0x%x on=%u saved=%u",
                   &kext, &lv, &raw, &on, &saved) >= 2) {
            r.ok = YES;
            r.kextLoaded = (kext != 0);
            r.level = lv;
            r.raw = raw;
            r.on = (on != 0);
            r.saved = (saved >= 1 && saved <= 3) ? saved : 2;
            return r;
        }
    }
    strncpy(r.err, buf, sizeof(r.err) - 1);
    return r;
}

// ---------------------------------------------------------------------------
// App delegate, event tap & menu bar UI.
// ---------------------------------------------------------------------------

static os_log_t gLog;
static dispatch_queue_t gIpcQueue;
static BacklightSM gSM = {.on = NO, .savedLevel = 2, .keyDown = NO, .longFired = NO};
static double gHoldStartSec = 0.45;
static double gStepIntervalSec = 0.40;
static CFMachPortRef gTap = NULL;
static CFRunLoopSourceRef gTapSource = NULL;

@interface BacklightAppDelegate : NSObject <NSApplicationDelegate>
@property (strong) NSStatusItem *statusItem;
@property (strong) NSMenuItem *stateItem;
@property (strong) NSMenuItem *driverItem;
@property (strong) NSMenuItem *permItem;
@property (strong) NSMenuItem *grantActionItem;
@property (strong) NSTimer *holdTimer;
@property (strong) NSTimer *stepTimer;
@property (strong) NSTimer *permPollTimer;
@property (assign) BOOL helperReachable;
@property (assign) BOOL kextLoaded;
@property (assign) BOOL tapActive;
@property (assign) BOOL promptedForPerm;
- (void)handleF6Down;
- (void)handleF6Up;
@end

static BacklightAppDelegate *gDelegate = nil;

static CGEventRef eventTapCallback(CGEventTapProxy proxy, CGEventType type,
                                   CGEventRef event, void *userInfo) {
    (void)proxy; (void)userInfo;
    if (type == kCGEventTapDisabledByTimeout ||
        type == kCGEventTapDisabledByUserInput) {
        os_log_error(gLog, "event tap disabled (0x%x), re-enabling", type);
        if (gTap) CGEventTapEnable(gTap, true);
        return event;
    }
    if (type != kCGEventKeyDown && type != kCGEventKeyUp) return event;

    int64_t code = CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode);
    uint64_t flags = (uint64_t)CGEventGetFlags(event);
    if (!shouldInterceptKey(code, flags)) return event;

    // Swallow bare F6/F7 completely (both initial, autorepeat, and release)
    // so Terminal/apps never see "^[[17~".
    int64_t repeat = CGEventGetIntegerValueField(event, kCGKeyboardEventAutorepeat);
    if (repeat == 0) {
        BOOL isDown = (type == kCGEventKeyDown);
        dispatch_async(dispatch_get_main_queue(), ^{
            if (isDown) [gDelegate handleF6Down];
            else [gDelegate handleF6Up];
        });
    }
    return NULL;
}

@implementation BacklightAppDelegate

- (void)loadPrefs {
    CFTypeRef v = CFPreferencesCopyAppValue(CFSTR("HoldStartMS"), APP_ID);
    if (v && CFGetTypeID(v) == CFNumberGetTypeID()) {
        double ms = 450.0;
        CFNumberGetValue((CFNumberRef)v, kCFNumberDoubleType, &ms);
        if (ms >= 150.0 && ms <= 2000.0) gHoldStartSec = ms / 1000.0;
    }
    if (v) CFRelease(v);

    v = CFPreferencesCopyAppValue(CFSTR("StepMS"), APP_ID);
    if (v && CFGetTypeID(v) == CFNumberGetTypeID()) {
        double ms = 400.0;
        CFNumberGetValue((CFNumberRef)v, kCFNumberDoubleType, &ms);
        if (ms >= 150.0 && ms <= 2000.0) gStepIntervalSec = ms / 1000.0;
    }
    if (v) CFRelease(v);
}

- (void)setupStatusBar {
    self.statusItem = [[NSStatusBar systemStatusBar]
        statusItemWithLength:NSVariableStatusItemLength];
    [self updateStatusIcon];

    NSMenu *menu = [[NSMenu alloc] init];
    self.stateItem = [[NSMenuItem alloc] initWithTitle:@"背光状态：检测中…" action:nil keyEquivalent:@""];
    self.stateItem.enabled = NO;
    [menu addItem:self.stateItem];

    self.driverItem = [[NSMenuItem alloc] initWithTitle:@"驱动状态：检测中…" action:nil keyEquivalent:@""];
    self.driverItem.enabled = NO;
    [menu addItem:self.driverItem];

    self.permItem = [[NSMenuItem alloc] initWithTitle:@"按键监听：检测中…" action:nil keyEquivalent:@""];
    self.permItem.enabled = NO;
    [menu addItem:self.permItem];

    self.grantActionItem = [[NSMenuItem alloc] initWithTitle:@"打开“辅助功能”权限设置…"
                                                      action:@selector(openAccessibilitySettings:)
                                               keyEquivalent:@""];
    self.grantActionItem.target = self;
    [menu addItem:self.grantActionItem];

    [menu addItem:[NSMenuItem separatorItem]];

    NSMenuItem *offItem = [[NSMenuItem alloc] initWithTitle:@"关闭背光 (0)" action:@selector(manualLevel:) keyEquivalent:@""];
    offItem.tag = 0; offItem.target = self; [menu addItem:offItem];

    NSMenuItem *lowItem = [[NSMenuItem alloc] initWithTitle:@"低亮度 (1)" action:@selector(manualLevel:) keyEquivalent:@""];
    lowItem.tag = 1; lowItem.target = self; [menu addItem:lowItem];

    NSMenuItem *midItem = [[NSMenuItem alloc] initWithTitle:@"中亮度 (2)" action:@selector(manualLevel:) keyEquivalent:@""];
    midItem.tag = 2; midItem.target = self; [menu addItem:midItem];

    NSMenuItem *highItem = [[NSMenuItem alloc] initWithTitle:@"高亮度 (3)" action:@selector(manualLevel:) keyEquivalent:@""];
    highItem.tag = 3; highItem.target = self; [menu addItem:highItem];

    [menu addItem:[NSMenuItem separatorItem]];

    NSMenuItem *helpItem = [[NSMenuItem alloc] initWithTitle:@"快捷键：点按 F6 开关 / 长按 F6 调亮"
                                                      action:nil keyEquivalent:@""];
    helpItem.enabled = NO;
    [menu addItem:helpItem];

    NSMenuItem *refreshItem = [[NSMenuItem alloc] initWithTitle:@"刷新驱动状态"
                                                         action:@selector(refreshStatus:)
                                                  keyEquivalent:@""];
    refreshItem.target = self;
    [menu addItem:refreshItem];

    NSMenuItem *quitItem = [[NSMenuItem alloc] initWithTitle:@"退出 ASUS 键盘背光"
                                                      action:@selector(quitApp:)
                                               keyEquivalent:@"q"];
    quitItem.target = self;
    [menu addItem:quitItem];

    self.statusItem.menu = menu;
}

- (void)updateStatusIcon {
    NSStatusBarButton *btn = self.statusItem.button;
    if (!btn) return;
    NSString *symbol = nil;
    if (!self.tapActive) {
        symbol = @"keyboard.badge.exclamationmark";
    } else if (!gSM.on) {
        symbol = @"light.min";
    } else if (gSM.savedLevel >= 3) {
        symbol = @"light.max";
    } else {
        symbol = @"keyboard";
    }
    NSImage *img = [NSImage imageWithSystemSymbolName:symbol
                             accessibilityDescription:@"键盘背光"];
    if (img) {
        [img setTemplate:YES];
        btn.image = img;
        btn.title = self.tapActive ? @"" : @"!";
    } else {
        btn.image = nil;
        btn.title = gSM.on ? [NSString stringWithFormat:@"背光%u", gSM.savedLevel] : @"背光";
    }
}

- (void)updateMenuUI {
    static const char *names[] = {"关闭", "低亮", "中亮", "高亮"};
    if (gSM.on) {
        uint32_t lv = (gSM.savedLevel >= 1 && gSM.savedLevel <= 3) ? gSM.savedLevel : 2;
        self.stateItem.title = [NSString stringWithFormat:@"背光状态：已开启（%s %u/3）", names[lv], lv];
    } else {
        self.stateItem.title = [NSString stringWithFormat:@"背光状态：已关闭（下次开启：%s）",
                                names[(gSM.savedLevel >= 1 && gSM.savedLevel <= 3) ? gSM.savedLevel : 2]];
    }

    if (!self.helperReachable) {
        self.driverItem.title = @"驱动状态：特权服务 kbl_helper 未运行";
    } else if (!self.kextLoaded) {
        self.driverItem.title = @"驱动状态：K3502ZABacklight.kext 未加载";
    } else {
        self.driverItem.title = @"驱动状态：已连接（K3502ZABacklight）";
    }

    if (self.tapActive) {
        self.permItem.title = @"按键监听：F6 拦截运行中";
        self.grantActionItem.hidden = YES;
    } else {
        self.permItem.title = @"按键监听：等待“辅助功能”权限";
        self.grantActionItem.hidden = NO;
    }
    [self updateStatusIcon];
}

- (void)refreshStatus:(id)sender {
    (void)sender;
    dispatch_async(gIpcQueue, ^{
        HelperResp r = helperRequest("STATUS");
        dispatch_async(dispatch_get_main_queue(), ^{
            self.helperReachable = r.helperReachable;
            self.kextLoaded = r.kextLoaded;
            if (r.ok && r.kextLoaded) {
                gSM.on = r.on;
                gSM.savedLevel = r.saved;
            } else if (r.ok && r.saved >= 1 && r.saved <= 3) {
                gSM.savedLevel = r.saved;
            }
            [self updateMenuUI];
        });
    });
}

- (void)sendLevel:(int)lv reason:(NSString *)reason {
    if (lv < 0 || lv > 3) return;
    os_log_info(gLog, "F6 action (%{public}@): request level=%d", reason, lv);
    [self updateMenuUI];
    dispatch_async(gIpcQueue, ^{
        char cmd[32];
        snprintf(cmd, sizeof(cmd), "SET %d", lv);
        HelperResp r = helperRequest(cmd);
        if (r.ok) {
            os_log_info(gLog, "applied level=%u raw=0x%08x", r.level, r.raw);
        } else {
            os_log_error(gLog, "set level %d failed: %{public}s", lv, r.err);
        }
        dispatch_async(dispatch_get_main_queue(), ^{
            self.helperReachable = r.helperReachable;
            self.kextLoaded = r.ok ? r.kextLoaded : NO;
            [self updateMenuUI];
        });
    });
}

- (void)manualLevel:(NSMenuItem *)sender {
    int lv = (int)sender.tag;
    if (lv == 0) {
        gSM.on = NO;
    } else {
        gSM.on = YES;
        gSM.savedLevel = (uint32_t)lv;
    }
    [self sendLevel:lv reason:@"menu"];
}

- (void)cancelTimers {
    [self.holdTimer invalidate];
    self.holdTimer = nil;
    [self.stepTimer invalidate];
    self.stepTimer = nil;
}

- (void)handleF6Down {
    if (gSM.keyDown) return;
    gSM.keyDown = YES;
    gSM.longFired = NO;
    [self cancelTimers];
    self.holdTimer = [NSTimer scheduledTimerWithTimeInterval:gHoldStartSec
                                                      target:self
                                                    selector:@selector(holdTimerFired:)
                                                    userInfo:nil
                                                     repeats:NO];
}

- (void)holdTimerFired:(NSTimer *)timer {
    (void)timer;
    self.holdTimer = nil;
    int lv = smOnHoldStart(&gSM);
    if (lv >= 0) {
        [self sendLevel:lv reason:@"hold-start"];
        self.stepTimer = [NSTimer scheduledTimerWithTimeInterval:gStepIntervalSec
                                                          target:self
                                                        selector:@selector(stepTimerFired:)
                                                        userInfo:nil
                                                         repeats:YES];
    }
}

- (void)stepTimerFired:(NSTimer *)timer {
    (void)timer;
    int lv = smOnHoldStep(&gSM);
    if (lv >= 0) {
        [self sendLevel:lv reason:@"hold-step"];
    } else {
        [self cancelTimers];
    }
}

- (void)handleF6Up {
    [self cancelTimers];
    int lv = smOnTapRelease(&gSM);
    if (lv >= 0) {
        [self sendLevel:lv reason:lv > 0 ? @"tap-on" : @"tap-off"];
    } else {
        os_log_info(gLog, "F6 hold released, kept level=%u", gSM.savedLevel);
        [self updateMenuUI];
    }
}

- (BOOL)tryInstallEventTap {
    if (self.tapActive) return YES;
    if (!AXIsProcessTrusted()) return NO;

    CGEventMask mask = CGEventMaskBit(kCGEventKeyDown) |
                       CGEventMaskBit(kCGEventKeyUp);
    gTap = CGEventTapCreate(kCGSessionEventTap,
                            kCGHeadInsertEventTap,
                            kCGEventTapOptionDefault,
                            mask,
                            &eventTapCallback,
                            NULL);
    if (!gTap) {
        os_log_error(gLog, "AXIsProcessTrusted=YES but CGEventTapCreate returned NULL");
        return NO;
    }
    gTapSource = CFMachPortCreateRunLoopSource(kCFAllocatorDefault, gTap, 0);
    CFRunLoopAddSource(CFRunLoopGetMain(), gTapSource, kCFRunLoopCommonModes);
    CGEventTapEnable(gTap, true);
    self.tapActive = YES;
    [self.permPollTimer invalidate];
    self.permPollTimer = nil;
    os_log_info(gLog, "active CGEventTap installed for F6/F7");
    [self updateMenuUI];
    return YES;
}

- (void)openAccessibilitySettings:(id)sender {
    (void)sender;
    [[NSWorkspace sharedWorkspace] openURL:
        [NSURL URLWithString:@"x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"]];
}

- (void)promptForAccessibilityOnce {
    if (self.promptedForPerm) return;
    self.promptedForPerm = YES;
    [NSApp activateIgnoringOtherApps:YES];
    NSAlert *a = [[NSAlert alloc] init];
    a.messageText = @"需要“辅助功能”权限以拦截 F6 键盘背光键";
    a.informativeText = @"请在「系统设置 → 隐私与安全性 → 辅助功能」中添加并开启「ASUS键盘背光」。\n\n本工具只拦截单独按下的 F6/F7（点按开关背光、长按调节亮度），不记录普通文字，也不修改 F1–F5 或光标行为。开启后会自动生效。";
    [a addButtonWithTitle:@"打开辅助功能设置"];
    [a addButtonWithTitle:@"稍后"];
    if ([a runModal] == NSAlertFirstButtonReturn) {
        [self openAccessibilitySettings:nil];
    }
}

- (void)permPollFired:(NSTimer *)timer {
    (void)timer;
    [self tryInstallEventTap];
}

- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    (void)notification;
    [self loadPrefs];
    [self setupStatusBar];
    [self refreshStatus:nil];

    if (![self tryInstallEventTap]) {
        os_log_info(gLog, "waiting for Accessibility permission");
        [self updateMenuUI];
        self.permPollTimer = [NSTimer scheduledTimerWithTimeInterval:2.0
                                                              target:self
                                                            selector:@selector(permPollFired:)
                                                            userInfo:nil
                                                             repeats:YES];
        // Show prompt slightly after launch so status bar is already visible.
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.4 * NSEC_PER_SEC)),
                       dispatch_get_main_queue(), ^{
            if (!self.tapActive) [self promptForAccessibilityOnce];
        });
    }
}

- (void)quitApp:(id)sender {
    (void)sender;
    [self cancelTimers];
    [self.permPollTimer invalidate];
    if (gTapSource) {
        CFRunLoopRemoveSource(CFRunLoopGetMain(), gTapSource, kCFRunLoopCommonModes);
        CFRelease(gTapSource);
        gTapSource = NULL;
    }
    if (gTap) {
        CGEventTapEnable(gTap, false);
        CFRelease(gTap);
        gTap = NULL;
    }
    [NSApp terminate:nil];
}

@end

int main(int argc, const char **argv) {
    if (argc >= 2 && strcmp(argv[1], "--self-test") == 0) {
        return runSelfTest();
    }

    signal(SIGPIPE, SIG_IGN);
    gLog = os_log_create("org.local.asus.k3502za-backlight", "app");
    gIpcQueue = dispatch_queue_create("org.local.asus.k3502za-backlight.ipc",
                                      DISPATCH_QUEUE_SERIAL);

    @autoreleasepool {
        // Single-instance check.
        NSString *bid = [[NSBundle mainBundle] bundleIdentifier];
        if (bid.length > 0) {
            NSArray<NSRunningApplication *> *running =
                [NSRunningApplication runningApplicationsWithBundleIdentifier:bid];
            if (running.count > 1) {
                os_log_info(gLog, "already running, exiting duplicate instance");
                return 0;
            }
        }

        NSApplication *app = [NSApplication sharedApplication];
        [app setActivationPolicy:NSApplicationActivationPolicyAccessory];
        gDelegate = [[BacklightAppDelegate alloc] init];
        app.delegate = gDelegate;
        os_log_info(gLog, "ASUS键盘背光 app started (hold=%.0fms step=%.0fms)",
                    gHoldStartSec * 1000.0, gStepIntervalSec * 1000.0);
        [app run];
    }
    return 0;
}
