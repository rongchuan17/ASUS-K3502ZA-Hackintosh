/* ft9366_unlock_app.m — Menu-bar custom fingerprint unlock app ("ASUS指纹解锁.app").
 *
 * Explicit security & capability boundaries:
 *   - Local custom unlock helper (NOT Apple Secure Enclave native Touch ID / Apple Pay).
 *   - Only opens USB sensor when the macOS lock screen is actually active
 *     (CGSessionCopyCurrentDictionary -> CGSSessionScreenIsLocked == YES) or
 *     when the user explicitly clicks "立即测试指纹验证".
 *   - Login password is ONLY stored if explicitly configured by the user,
 *     encrypted in the user's macOS Login Keychain (service "org.local.asus.ft9366-unlock").
 *     Password buffers are zeroed immediately after use via memset_s.
 *   - Requires macOS Accessibility permission (AXIsProcessTrusted) to type into
 *     the lock screen password field.
 */
#import <ApplicationServices/ApplicationServices.h>
#import <Cocoa/Cocoa.h>
#import <Security/Security.h>
#import <dispatch/dispatch.h>
#import <os/log.h>

#include "ft9366_macos.h"

#include <assert.h>
#include <signal.h>
#include <string.h>
#include <unistd.h>

#define APP_PREF_ID CFSTR("org.local.asus.ft9366-unlock")
#define KC_SERVICE  "org.local.asus.ft9366-unlock"
#define KVK_RETURN  36

static os_log_t gLog;

// ---------------------------------------------------------------------------
// Keychain storage (macOS Login Keychain; zero plaintext files).
// ---------------------------------------------------------------------------

static NSString *currentAccountName(void) {
    return NSUserName() ?: @"user";
}

static BOOL keychainHasPassword(void) {
    NSDictionary *q = @{
        (__bridge id)kSecClass: (__bridge id)kSecClassGenericPassword,
        (__bridge id)kSecAttrService: @KC_SERVICE,
        (__bridge id)kSecAttrAccount: currentAccountName(),
        (__bridge id)kSecReturnAttributes: @YES,
        (__bridge id)kSecMatchLimit: (__bridge id)kSecMatchLimitOne,
    };
    CFTypeRef item = NULL;
    OSStatus st = SecItemCopyMatching((__bridge CFDictionaryRef)q, &item);
    if (item) CFRelease(item);
    return st == errSecSuccess;
}

static BOOL keychainSavePassword(NSString *password, OSStatus *errOut) {
    NSData *pwData = [password dataUsingEncoding:NSUTF8StringEncoding];
    if (!pwData || pwData.length == 0) return NO;

    NSDictionary *q = @{
        (__bridge id)kSecClass: (__bridge id)kSecClassGenericPassword,
        (__bridge id)kSecAttrService: @KC_SERVICE,
        (__bridge id)kSecAttrAccount: currentAccountName(),
    };
    (void)SecItemDelete((__bridge CFDictionaryRef)q);

    NSDictionary *add = @{
        (__bridge id)kSecClass: (__bridge id)kSecClassGenericPassword,
        (__bridge id)kSecAttrService: @KC_SERVICE,
        (__bridge id)kSecAttrAccount: currentAccountName(),
        (__bridge id)kSecAttrLabel: @"ASUS 指纹锁屏解锁密码",
        (__bridge id)kSecValueData: pwData,
    };
    OSStatus st = SecItemAdd((__bridge CFDictionaryRef)add, NULL);
    if (errOut) *errOut = st;
    return st == errSecSuccess;
}

static void keychainDeletePassword(void) {
    NSDictionary *q = @{
        (__bridge id)kSecClass: (__bridge id)kSecClassGenericPassword,
        (__bridge id)kSecAttrService: @KC_SERVICE,
        (__bridge id)kSecAttrAccount: currentAccountName(),
    };
    (void)SecItemDelete((__bridge CFDictionaryRef)q);
}

static BOOL keychainReadPassword(char *buf, size_t cap) {
    if (!buf || cap == 0) return NO;
    memset(buf, 0, cap);
    NSDictionary *q = @{
        (__bridge id)kSecClass: (__bridge id)kSecClassGenericPassword,
        (__bridge id)kSecAttrService: @KC_SERVICE,
        (__bridge id)kSecAttrAccount: currentAccountName(),
        (__bridge id)kSecReturnData: @YES,
        (__bridge id)kSecMatchLimit: (__bridge id)kSecMatchLimitOne,
    };
    CFTypeRef out = NULL;
    OSStatus st = SecItemCopyMatching((__bridge CFDictionaryRef)q, &out);
    if (st != errSecSuccess || !out) return NO;

    NSData *data = (__bridge_transfer NSData *)out;
    if (data.length == 0 || data.length >= cap) return NO;
    memcpy(buf, data.bytes, data.length);
    buf[data.length] = '\0';
    return YES;
}

// ---------------------------------------------------------------------------
// Screen lock detection & keystroke injection (Accessibility required).
// ---------------------------------------------------------------------------

static BOOL isScreenLocked(void) {
    CFDictionaryRef d = CGSessionCopyCurrentDictionary();
    if (!d) return NO;
    CFTypeRef v = CFDictionaryGetValue(d, CFSTR("CGSSessionScreenIsLocked"));
    BOOL locked = (v && CFGetTypeID(v) == CFBooleanGetTypeID() &&
                   CFBooleanGetValue((CFBooleanRef)v));
    CFRelease(d);
    return locked;
}

static void postReturnKey(CGEventSourceRef src) {
    CGEventRef down = CGEventCreateKeyboardEvent(src, KVK_RETURN, true);
    CGEventRef up   = CGEventCreateKeyboardEvent(src, KVK_RETURN, false);
    if (down) { CGEventPost(kCGHIDEventTap, down); CFRelease(down); }
    usleep(15000);
    if (up)   { CGEventPost(kCGHIDEventTap, up);   CFRelease(up);   }
}

static void typePasswordAndSubmit(const char *utf8) {
    if (!utf8 || !*utf8) return;
    NSString *s = [NSString stringWithUTF8String:utf8];
    if (!s || s.length == 0) return;

    CGEventSourceRef src = CGEventSourceCreate(kCGEventSourceStateHIDSystemState);
    if (!src) return;

    NSUInteger len = s.length;
    for (NSUInteger i = 0; i < len; i++) {
        UniChar ch = [s characterAtIndex:i];
        CGEventRef down = CGEventCreateKeyboardEvent(src, 0, true);
        CGEventRef up   = CGEventCreateKeyboardEvent(src, 0, false);
        if (down) {
            CGEventKeyboardSetUnicodeString(down, 1, &ch);
            CGEventPost(kCGHIDEventTap, down);
            CFRelease(down);
        }
        usleep(12000);
        if (up) {
            CGEventKeyboardSetUnicodeString(up, 1, &ch);
            CGEventPost(kCGHIDEventTap, up);
            CFRelease(up);
        }
        usleep(12000);
    }
    usleep(30000);
    postReturnKey(src);
    CFRelease(src);
}

// ---------------------------------------------------------------------------
// App delegate & lock-screen worker.
// ---------------------------------------------------------------------------

typedef struct {
    volatile sig_atomic_t stopWorker;
    BOOL requireLocked;
} WorkerCancelCtx;

static bool workerShouldCancel(void *vctx) {
    WorkerCancelCtx *c = (WorkerCancelCtx *)vctx;
    if (!c) return true;
    if (c->stopWorker) return true;
    if (c->requireLocked && !isScreenLocked()) return true;
    return false;
}

@interface UnlockAppDelegate : NSObject <NSApplicationDelegate>
@property (strong) NSStatusItem *statusItem;
@property (strong) NSMenuItem *fingersItem;
@property (strong) NSMenuItem *statusMenuItem;
@property (strong) NSMenuItem *toggleItem;
@property (strong) NSMenuItem *pwSetItem;
@property (strong) NSMenuItem *pwClearItem;
@property (strong) NSMenuItem *permItem;
@property (strong) NSTimer *pollTimer;
@property (assign) BOOL unlockEnabled;
@property (assign) BOOL workerRunning;
@property (assign) BOOL sleeping;
@property (assign) int enrolledCount;
@property (strong) NSString *enrolledSummary;
@end

static WorkerCancelCtx gWorkerCancel = {.stopWorker = 0, .requireLocked = YES};
static dispatch_queue_t gUsbQueue;

@implementation UnlockAppDelegate

- (void)loadPrefs {
    CFTypeRef v = CFPreferencesCopyAppValue(CFSTR("LockUnlockEnabled"), APP_PREF_ID);
    self.unlockEnabled = YES;
    if (v && CFGetTypeID(v) == CFBooleanGetTypeID()) {
        self.unlockEnabled = CFBooleanGetValue((CFBooleanRef)v);
    }
    if (v) CFRelease(v);
}

- (void)saveUnlockEnabled:(BOOL)enabled {
    self.unlockEnabled = enabled;
    CFPreferencesSetAppValue(CFSTR("LockUnlockEnabled"),
                             enabled ? kCFBooleanTrue : kCFBooleanFalse,
                             APP_PREF_ID);
    CFPreferencesAppSynchronize(APP_PREF_ID);
}

- (void)refreshEnrolledList {
    char names[16][64];
    size_t counts[16];
    int n = ft_store_list(names, 16, counts);
    self.enrolledCount = n;
    if (n <= 0) {
        self.enrolledSummary = @"未录入指纹（请用 ft9366ctl enroll 录入）";
    } else {
        NSMutableArray *arr = [NSMutableArray array];
        for (int i = 0; i < n; i++) {
            [arr addObject:[NSString stringWithUTF8String:names[i]]];
        }
        self.enrolledSummary = [NSString stringWithFormat:@"已录入 %d 枚：%@",
                                n, [arr componentsJoinedByString:@"、"]];
    }
}

- (void)updateUI {
    [self refreshEnrolledList];
    BOOL trusted = AXIsProcessTrusted();
    BOOL hasPw = keychainHasPassword();

    self.fingersItem.title = [NSString stringWithFormat:@"指纹模板：%@", self.enrolledSummary];

    if (self.enrolledCount == 0) {
        self.statusMenuItem.title = @"锁屏解锁：请先录入指纹";
    } else if (!hasPw) {
        self.statusMenuItem.title = @"锁屏解锁：未设置钥匙串密码（仅验证可用）";
    } else if (!trusted) {
        self.statusMenuItem.title = @"锁屏解锁：等待“辅助功能”权限";
    } else if (!self.unlockEnabled) {
        self.statusMenuItem.title = @"锁屏解锁：已暂停";
    } else if (self.workerRunning) {
        self.statusMenuItem.title = @"锁屏解锁：指纹传感器等待触摸中…";
    } else {
        self.statusMenuItem.title = @"锁屏解锁：待机中（锁屏时自动启用）";
    }

    self.toggleItem.title = self.unlockEnabled ? @"暂停锁屏指纹解锁" : @"启用锁屏指纹解锁";
    self.pwClearItem.hidden = !hasPw;
    self.permItem.hidden = trusted;

    NSStatusBarButton *btn = self.statusItem.button;
    if (btn) {
        NSString *sym = (self.enrolledCount > 0 && hasPw && trusted && self.unlockEnabled)
            ? @"touchid" : @"hand.raised";
        NSImage *img = [NSImage imageWithSystemSymbolName:sym
                                 accessibilityDescription:@"指纹解锁"];
        if (img) {
            [img setTemplate:YES];
            btn.image = img;
            btn.title = @"";
        } else {
            btn.image = nil;
            btn.title = @"指纹";
        }
    }
}

- (void)setupStatusBar {
    self.statusItem = [[NSStatusBar systemStatusBar]
        statusItemWithLength:NSVariableStatusItemLength];

    NSMenu *menu = [[NSMenu alloc] init];
    self.fingersItem = [[NSMenuItem alloc] initWithTitle:@"指纹模板：检测中…" action:nil keyEquivalent:@""];
    self.fingersItem.enabled = NO;
    [menu addItem:self.fingersItem];

    self.statusMenuItem = [[NSMenuItem alloc] initWithTitle:@"锁屏解锁：检测中…" action:nil keyEquivalent:@""];
    self.statusMenuItem.enabled = NO;
    [menu addItem:self.statusMenuItem];

    self.permItem = [[NSMenuItem alloc] initWithTitle:@"打开“辅助功能”权限设置…"
                                               action:@selector(openAccessibility:)
                                        keyEquivalent:@""];
    self.permItem.target = self;
    [menu addItem:self.permItem];

    [menu addItem:[NSMenuItem separatorItem]];

    NSMenuItem *testItem = [[NSMenuItem alloc] initWithTitle:@"立即测试指纹验证（10 秒）"
                                                      action:@selector(testVerify:)
                                               keyEquivalent:@""];
    testItem.target = self;
    [menu addItem:testItem];

    self.toggleItem = [[NSMenuItem alloc] initWithTitle:@"暂停锁屏指纹解锁"
                                                 action:@selector(toggleUnlock:)
                                          keyEquivalent:@""];
    self.toggleItem.target = self;
    [menu addItem:self.toggleItem];

    [menu addItem:[NSMenuItem separatorItem]];

    self.pwSetItem = [[NSMenuItem alloc] initWithTitle:@"设置锁屏解锁密码（存入钥匙串）…"
                                                action:@selector(configurePassword:)
                                         keyEquivalent:@""];
    self.pwSetItem.target = self;
    [menu addItem:self.pwSetItem];

    self.pwClearItem = [[NSMenuItem alloc] initWithTitle:@"清除已保存的解锁密码"
                                                  action:@selector(clearPassword:)
                                           keyEquivalent:@""];
    self.pwClearItem.target = self;
    [menu addItem:self.pwClearItem];

    [menu addItem:[NSMenuItem separatorItem]];

    NSMenuItem *note = [[NSMenuItem alloc] initWithTitle:@"说明：本地指纹解锁（非原生 Touch ID）"
                                                  action:nil keyEquivalent:@""];
    note.enabled = NO;
    [menu addItem:note];

    NSMenuItem *quitItem = [[NSMenuItem alloc] initWithTitle:@"退出 ASUS 指纹解锁"
                                                      action:@selector(quitApp:)
                                               keyEquivalent:@"q"];
    quitItem.target = self;
    [menu addItem:quitItem];

    self.statusItem.menu = menu;
    [self updateUI];
}

- (void)openAccessibility:(id)sender {
    (void)sender;
    [[NSWorkspace sharedWorkspace] openURL:
        [NSURL URLWithString:@"x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"]];
}

- (void)toggleUnlock:(id)sender {
    (void)sender;
    [self saveUnlockEnabled:!self.unlockEnabled];
    if (!self.unlockEnabled) gWorkerCancel.stopWorker = 1;
    [self updateUI];
}

- (void)configurePassword:(id)sender {
    (void)sender;
    [NSApp activateIgnoringOtherApps:YES];
    NSAlert *a = [[NSAlert alloc] init];
    a.messageText = @"设置锁屏指纹解锁密码";
    a.informativeText = @"密码将加密保存在你的 macOS 登录钥匙串中（不写明文文件），仅在锁屏且指纹验证通过时自动输入解锁。可随时在菜单栏清除。";
    [a addButtonWithTitle:@"保存"];
    [a addButtonWithTitle:@"取消"];

    NSSecureTextField *field = [[NSSecureTextField alloc] initWithFrame:NSMakeRect(0, 0, 260, 24)];
    field.placeholderString = @"输入当前 macOS 登录密码";
    a.accessoryView = field;
    [a.window setInitialFirstResponder:field];

    if ([a runModal] == NSAlertFirstButtonReturn) {
        NSString *pw = field.stringValue;
        if (pw.length > 0) {
            OSStatus st = errSecSuccess;
            if (keychainSavePassword(pw, &st)) {
                os_log_info(gLog, "unlock password stored in Keychain");
            } else {
                NSAlert *e = [[NSAlert alloc] init];
                e.messageText = @"保存到钥匙串失败";
                e.informativeText = [NSString stringWithFormat:@"OSStatus = %d", (int)st];
                [e runModal];
            }
        }
    }
    [self updateUI];
}

- (void)clearPassword:(id)sender {
    (void)sender;
    keychainDeletePassword();
    os_log_info(gLog, "unlock password deleted from Keychain");
    [self updateUI];
}

- (void)testVerify:(id)sender {
    (void)sender;
    if (self.workerRunning) return;
    [self refreshEnrolledList];
    if (self.enrolledCount == 0) {
        [NSApp activateIgnoringOtherApps:YES];
        NSAlert *a = [[NSAlert alloc] init];
        a.messageText = @"尚未录入指纹";
        a.informativeText = @"请先在终端运行：ft9366ctl enroll right-index";
        [a runModal];
        return;
    }

    self.workerRunning = YES;
    [self updateUI];

    dispatch_async(gUsbQueue, ^{
        char names[16][64];
        FtTemplateSet sets[16];
        int nf = ft_store_load_all_for_user(currentAccountName().UTF8String, names, sets, 16);

        char err[256] = {0};
        FtDevice *dev = ft_dev_open(err, sizeof(err));
        NSString *title = @"验证失败";
        NSString *body = @"";

        if (!dev) {
            body = [NSString stringWithFormat:@"无法打开传感器：%s", err];
        } else {
            gWorkerCancel.stopWorker = 0;
            gWorkerCancel.requireLocked = NO;
            FtTouchCapture cap;
            int rc = ft_dev_wait_touch_cb(dev, 10, workerShouldCancel, &gWorkerCancel,
                                          &cap, err, sizeof(err));
            ft_dev_close(dev);
            if (rc == 1) {
                title = @"等待超时";
                body = @"10 秒内未检测到手指触摸。";
            } else if (rc != 0) {
                body = [NSString stringWithFormat:@"采样出错：%s", err];
            } else if (cap.validTemplates == 0) {
                body = @"指纹细节不足，请平贴并稍微按实。";
            } else {
                NSString *matched = nil;
                FtMatchResult best = {.score = 0, .ratio = 0.0f, .overlap = 0};
                for (int i = 0; i < nf; i++) {
                    FtMatchResult r;
                    if (ft_match_capture(&cap, &sets[i], &r)) {
                        matched = [NSString stringWithUTF8String:names[i]];
                        best = r;
                        break;
                    }
                    if (r.score > best.score || (r.score == best.score && r.ratio > best.ratio)) {
                        best = r;
                    }
                }
                if (matched) {
                    title = @"指纹匹配成功";
                    body = [NSString stringWithFormat:@"识别手指：%@（score=%d，ratio=%.2f）",
                            matched, best.score, best.ratio];
                } else {
                    title = @"指纹不匹配";
                    body = [NSString stringWithFormat:@"最高分 score=%d，ratio=%.2f（需 >=%d 且 >=%.2f）",
                            best.score, best.ratio, FT_ACCEPT_SCORE, FT_ACCEPT_RATIO];
                }
            }
        }
        for (int i = 0; i < nf; i++) ft_tset_free(&sets[i]);

        dispatch_async(dispatch_get_main_queue(), ^{
            self.workerRunning = NO;
            [self updateUI];
            [NSApp activateIgnoringOtherApps:YES];
            NSAlert *a = [[NSAlert alloc] init];
            a.messageText = title;
            a.informativeText = body;
            [a runModal];
        });
    });
}

- (void)startLockScreenWorkerIfNeeded {
    if (self.workerRunning || self.sleeping || !self.unlockEnabled) return;
    if (!isScreenLocked()) return;
    if (!AXIsProcessTrusted() || !keychainHasPassword()) return;

    [self refreshEnrolledList];
    if (self.enrolledCount == 0) return;

    self.workerRunning = YES;
    gWorkerCancel.stopWorker = 0;
    gWorkerCancel.requireLocked = YES;
    os_log_info(gLog, "screen locked: starting FT9366 unlock loop");

    dispatch_async(gUsbQueue, ^{
        char names[16][64];
        FtTemplateSet sets[16];
        int nf = ft_store_load_all_for_user(currentAccountName().UTF8String, names, sets, 16);
        if (nf <= 0) {
            dispatch_async(dispatch_get_main_queue(), ^{
                self.workerRunning = NO;
                [self updateUI];
            });
            return;
        }

        char err[256] = {0};
        FtDevice *dev = ft_dev_open(err, sizeof(err));
        if (!dev) {
            os_log_error(gLog, "lock worker failed to open USB: %{public}s", err);
            for (int i = 0; i < nf; i++) ft_tset_free(&sets[i]);
            dispatch_async(dispatch_get_main_queue(), ^{
                self.workerRunning = NO;
                [self updateUI];
            });
            return;
        }

        while (!workerShouldCancel(&gWorkerCancel)) {
            FtTouchCapture cap;
            int rc = ft_dev_wait_touch_cb(dev, 0, workerShouldCancel, &gWorkerCancel,
                                          &cap, err, sizeof(err));
            if (rc != 0) break;

            bool matched = false;
            if (cap.validTemplates > 0) {
                for (int i = 0; i < nf; i++) {
                    if (ft_match_capture(&cap, &sets[i], NULL)) {
                        matched = true;
                        os_log_info(gLog, "lock screen matched finger=%{public}s", names[i]);
                        break;
                    }
                }
            }

            if (matched && isScreenLocked()) {
                char pw[256];
                if (keychainReadPassword(pw, sizeof(pw))) {
                    typePasswordAndSubmit(pw);
                    memset_s(pw, sizeof(pw), 0, sizeof(pw));
                    /* Give loginwindow time to unlock before polling again. */
                    for (int t = 0; t < 25 && isScreenLocked() && !gWorkerCancel.stopWorker; t++) {
                        usleep(100000);
                    }
                } else {
                    os_log_error(gLog, "keychain locked or password unavailable during lock screen");
                    usleep(500000);
                }
            } else {
                (void)ft_dev_wait_removal_cb(dev, 3, workerShouldCancel, &gWorkerCancel,
                                             err, sizeof(err));
            }
        }

        ft_dev_close(dev);
        for (int i = 0; i < nf; i++) ft_tset_free(&sets[i]);
        os_log_info(gLog, "lock screen worker stopped");

        dispatch_async(dispatch_get_main_queue(), ^{
            self.workerRunning = NO;
            [self updateUI];
        });
    });
}

- (void)pollTick:(NSTimer *)timer {
    (void)timer;
    [self startLockScreenWorkerIfNeeded];
    [self updateUI];
}

- (void)onWillSleep:(NSNotification *)note {
    (void)note;
    self.sleeping = YES;
    gWorkerCancel.stopWorker = 1;
    os_log_info(gLog, "system going to sleep: stopping sensor");
}

- (void)onDidWake:(NSNotification *)note {
    (void)note;
    self.sleeping = NO;
    os_log_info(gLog, "system woke up");
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(1.0 * NSEC_PER_SEC)),
                   dispatch_get_main_queue(), ^{
        [self startLockScreenWorkerIfNeeded];
        [self updateUI];
    });
}

- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    (void)notification;
    [self loadPrefs];
    [self setupStatusBar];

    NSNotificationCenter *wc = [[NSWorkspace sharedWorkspace] notificationCenter];
    [wc addObserver:self selector:@selector(onWillSleep:)
               name:NSWorkspaceWillSleepNotification object:nil];
    [wc addObserver:self selector:@selector(onDidWake:)
               name:NSWorkspaceDidWakeNotification object:nil];
    [wc addObserver:self selector:@selector(onDidWake:)
               name:NSWorkspaceScreensDidWakeNotification object:nil];

    self.pollTimer = [NSTimer scheduledTimerWithTimeInterval:1.0
                                                      target:self
                                                    selector:@selector(pollTick:)
                                                    userInfo:nil
                                                     repeats:YES];
}

- (void)quitApp:(id)sender {
    (void)sender;
    gWorkerCancel.stopWorker = 1;
    [self.pollTimer invalidate];
    [NSApp terminate:nil];
}

@end

static int runSelfTest(void) {
    assert(ft_store_valid_name("right-index") == true);
    assert(ft_store_valid_name("../evil") == false);
    assert(ft_store_valid_name("bad name") == false);
    puts("PASS: ASUS指纹解锁 app self-test passed.");
    return 0;
}

int main(int argc, const char **argv) {
    if (argc >= 2 && strcmp(argv[1], "--self-test") == 0) {
        return runSelfTest();
    }

    signal(SIGPIPE, SIG_IGN);
    gLog = os_log_create("org.local.asus.ft9366-unlock", "app");
    gUsbQueue = dispatch_queue_create("org.local.asus.ft9366-unlock.usb",
                                      DISPATCH_QUEUE_SERIAL);

    @autoreleasepool {
        NSString *bid = [[NSBundle mainBundle] bundleIdentifier];
        if (bid.length > 0) {
            NSArray<NSRunningApplication *> *running =
                [NSRunningApplication runningApplicationsWithBundleIdentifier:bid];
            if (running.count > 1) return 0;
        }

        NSApplication *app = [NSApplication sharedApplication];
        [app setActivationPolicy:NSApplicationActivationPolicyAccessory];
        UnlockAppDelegate *del = [[UnlockAppDelegate alloc] init];
        app.delegate = del;
        os_log_info(gLog, "ASUS指纹解锁 started");
        [app run];
    }
    return 0;
}
