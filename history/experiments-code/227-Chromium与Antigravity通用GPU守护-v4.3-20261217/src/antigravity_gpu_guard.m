// antigravity_gpu_guard.m (v4.3: unlock GPU rasterization on v25 + GPU mem cap + auto-detect)
// Event-driven macOS LaunchAgent for ASUS K3502ZA (Iris Xe -> TGL spoof, 2880x1620 @ 120Hz).
// Based on v4.2 and verified by 226-Chromium与Electron解放GPU加速实测-20261217 (Edge 158 U0-U3/M0-M3
// + Electron 44.9.1 OpenCode E0-E3): on v25 clean graphics stack, re-enabling GPU rasterization
// cuts WindowServer peak CPU by ~50%, total power by ~32%, BCS uploads by 52-72%, and 120Hz >12ms
// drops by 71% while keeping IOSurface regions minimal (9-12 regions, 0.0 MB resident) and 0 resets.
//
// Automatically detects Electron apps and Chromium-based browsers on launch (and at login
// startup scan) and ensures they run with 7 verified switches (GPU rasterization ENABLED):
//   --disable-skia-graphite
//   --disable-zero-copy
//   --disable-gpu-memory-buffer-compositor-resources
//   --force-prefers-reduced-motion
//   --force-gpu-mem-available-mb=256
//   --force-gpu-mem-discardable-limit-mb=64
//   --skia-resource-cache-limit-mb=64
// without modifying any .app bundle or code signature.
//
// Auto-detection rules:
//   - Only top-level GUI apps (not nested inside another .app, not under /System, /Library, /usr).
//   - Matches any .app containing Contents/Frameworks/Electron Framework.framework, OR any
//     Contents/Frameworks/*.framework (excluding Chromium Embedded Framework.framework) with
//     Chromium's Versions/Current/Libraries/{libvk_swiftshader.dylib | libEGL.dylib+libGLESv2.dylib} + Helpers/.
//   - Built-in exclusions: com.apple.*, com.obsproject.obs-studio.
//   - Optional user exclusions: ~/Library/Application Support/K3502ZA-AntigravityGPUGuard/exclude.txt
//     (one CFBundleIdentifier per line, '#' comments supported).

#import <Cocoa/Cocoa.h>
#include <signal.h>
#include <sys/sysctl.h>
#include <sys/time.h>
#include <unistd.h>

static const double kLaunchInterceptAgeSec  = 15.0;
static const double kStartupInterceptAgeSec = 90.0;
static const double kFreshBootUptimeSec     = 180.0;
static const double kCooldownSec            = 6.0;

static NSArray<NSString *> *RequiredSwitches(void) {
    return @[
        @"--disable-skia-graphite",
        @"--disable-zero-copy",
        @"--disable-gpu-memory-buffer-compositor-resources",
        @"--force-prefers-reduced-motion",
        @"--force-gpu-mem-available-mb=256",
        @"--force-gpu-mem-discardable-limit-mb=64",
        @"--skia-resource-cache-limit-mb=64",
    ];
}

static void LogMsg(NSString *fmt, ...) NS_FORMAT_FUNCTION(1, 2);
static void LogMsg(NSString *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    NSString *body = [[NSString alloc] initWithFormat:fmt arguments:ap];
    va_end(ap);

    NSDateFormatter *df = [[NSDateFormatter alloc] init];
    df.dateFormat = @"yyyy-MM-dd HH:mm:ss.SSS";
    NSString *line = [NSString stringWithFormat:@"[%@] [agy-gpu-guard-v4.3] %@\n",
                      [df stringFromDate:[NSDate date]], body];
    fwrite(line.UTF8String, 1, strlen(line.UTF8String), stderr);
    fflush(stderr);
}

static double ReadSystemUptimeSeconds(void) {
    struct timeval boottime;
    size_t len = sizeof(boottime);
    int mib[2] = { CTL_KERN, KERN_BOOTTIME };
    if (sysctl(mib, 2, &boottime, &len, NULL, 0) != 0) {
        return -1.0;
    }
    struct timeval now;
    gettimeofday(&now, NULL);
    double bootSec = (double)boottime.tv_sec + (double)boottime.tv_usec / 1e6;
    double nowSec  = (double)now.tv_sec + (double)now.tv_usec / 1e6;
    return (nowSec >= bootSec) ? (nowSec - bootSec) : 0.0;
}

static NSSet<NSString *> *LoadExcludedBundleIds(void) {
    NSMutableSet<NSString *> *excluded = [NSMutableSet setWithArray:@[
        @"com.obsproject.obs-studio",
    ]];
    NSString *path = [NSHomeDirectory() stringByAppendingPathComponent:
                      @"Library/Application Support/K3502ZA-AntigravityGPUGuard/exclude.txt"];
    NSString *content = [NSString stringWithContentsOfFile:path encoding:NSUTF8StringEncoding error:nil];
    if (content) {
        for (NSString *raw in [content componentsSeparatedByCharactersInSet:[NSCharacterSet newlineCharacterSet]]) {
            NSString *line = [raw stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
            if (line.length == 0 || [line hasPrefix:@"#"]) continue;
            [excluded addObject:line];
        }
    }
    return excluded;
}

// Core bundle framework detection (ignoring user exclude.txt when applyUserExclude == NO).
static NSString *DetectGuardedAppKindInternal(NSString *bundlePath, NSString *bundleId, BOOL applyUserExclude) {
    if (!bundlePath || bundlePath.length == 0) return nil;
    if (bundleId && [bundleId hasPrefix:@"com.apple."]) return nil;
    if (bundleId) {
        if ([bundleId isEqualToString:@"com.obsproject.obs-studio"]) return nil;
        if (applyUserExclude && [LoadExcludedBundleIds() containsObject:bundleId]) return nil;
    }

    // Skip system/library/utilities locations
    if ([bundlePath hasPrefix:@"/System/"] ||
        [bundlePath hasPrefix:@"/Library/"] ||
        [bundlePath hasPrefix:@"/usr/"] ||
        [bundlePath hasPrefix:@"/Applications/Utilities/"]) {
        return nil;
    }
    // Skip nested helper .app bundles (e.g. Foo.app/Contents/Frameworks/.../Helper.app)
    NSString *parent = [bundlePath stringByDeletingLastPathComponent];
    if ([parent containsString:@".app/"]) {
        return nil;
    }

    NSFileManager *fm = [NSFileManager defaultManager];
    NSString *fwDir = [bundlePath stringByAppendingPathComponent:@"Contents/Frameworks"];
    BOOL isDir = NO;
    if (![fm fileExistsAtPath:fwDir isDirectory:&isDir] || !isDir) {
        return nil;
    }

    // 1. Electron apps
    NSString *electronFw = [fwDir stringByAppendingPathComponent:@"Electron Framework.framework"];
    if ([fm fileExistsAtPath:electronFw]) {
        return @"electron";
    }

    // 2. Full Chromium-based browsers (Chrome, Edge, Quark, Brave, Arc, Opera, Vivaldi, etc.)
    NSArray<NSString *> *items = [fm contentsOfDirectoryAtPath:fwDir error:nil];
    for (NSString *item in items) {
        if (![item hasSuffix:@".framework"]) continue;
        // Skip pure embedded CEF (used by native apps like OBS, Steam, etc.)
        if ([item isEqualToString:@"Chromium Embedded Framework.framework"]) continue;

        NSString *base = [fwDir stringByAppendingPathComponent:item];
        NSArray<NSString *> *roots = @[
            [base stringByAppendingPathComponent:@"Versions/Current"],
            base,
        ];
        for (NSString *root in roots) {
            NSString *swift = [root stringByAppendingPathComponent:@"Libraries/libvk_swiftshader.dylib"];
            NSString *egl   = [root stringByAppendingPathComponent:@"Libraries/libEGL.dylib"];
            NSString *gles  = [root stringByAppendingPathComponent:@"Libraries/libGLESv2.dylib"];
            NSString *hlp   = [root stringByAppendingPathComponent:@"Helpers"];
            BOOL hlpDir = NO;
            BOOL hasChromiumLib = [fm fileExistsAtPath:swift] ||
                                  ([fm fileExistsAtPath:egl] && [fm fileExistsAtPath:gles]);
            if (hasChromiumLib &&
                [fm fileExistsAtPath:hlp isDirectory:&hlpDir] && hlpDir) {
                return @"chromium";
            }
        }
    }
    return nil;
}

static NSString *DetectGuardedAppKind(NSString *bundlePath, NSString *bundleId) {
    return DetectGuardedAppKindInternal(bundlePath, bundleId, YES);
}

// Reads argv[0..argc-1] for pid via KERN_PROCARGS2. Returns nil on failure.
static NSArray<NSString *> *ReadProcessArgv(pid_t pid) {
    if (pid <= 0) return nil;
    int mib[3] = { CTL_KERN, KERN_PROCARGS2, pid };
    size_t size = 0;
    if (sysctl(mib, 3, NULL, &size, NULL, 0) != 0 || size < sizeof(int) + 2) {
        return nil;
    }
    size += 4096;
    char *buf = (char *)calloc(1, size);
    if (!buf) return nil;
    if (sysctl(mib, 3, buf, &size, NULL, 0) != 0 || size < sizeof(int) + 2) {
        free(buf);
        return nil;
    }

    int argc = 0;
    memcpy(&argc, buf, sizeof(int));
    if (argc <= 0 || argc > 512) {
        free(buf);
        return nil;
    }

    size_t pos = sizeof(int);
    while (pos < size && buf[pos] != '\0') pos++;
    while (pos < size && buf[pos] == '\0') pos++;

    NSMutableArray<NSString *> *argv = [NSMutableArray arrayWithCapacity:(NSUInteger)argc];
    for (int i = 0; i < argc && pos < size; i++) {
        size_t end = pos;
        while (end < size && buf[end] != '\0') end++;
        NSString *s = [[NSString alloc] initWithBytes:(buf + pos)
                                               length:(end - pos)
                                             encoding:NSUTF8StringEncoding];
        if (!s) {
            s = [[NSString alloc] initWithBytes:(buf + pos)
                                         length:(end - pos)
                                       encoding:NSISOLatin1StringEncoding];
        }
        if (s) [argv addObject:s];
        pos = end + 1;
    }
    free(buf);
    return argv;
}

static double ReadProcessAgeSeconds(pid_t pid) {
    if (pid <= 0) return -1.0;
    struct kinfo_proc kp;
    memset(&kp, 0, sizeof(kp));
    size_t len = sizeof(kp);
    int mib[4] = { CTL_KERN, KERN_PROC, KERN_PROC_PID, pid };
    if (sysctl(mib, 4, &kp, &len, NULL, 0) != 0 || len == 0) {
        return -1.0;
    }
    struct timeval now;
    gettimeofday(&now, NULL);
    double startSec = (double)kp.kp_proc.p_starttime.tv_sec +
                      (double)kp.kp_proc.p_starttime.tv_usec / 1e6;
    double nowSec   = (double)now.tv_sec + (double)now.tv_usec / 1e6;
    return (nowSec >= startSec) ? (nowSec - startSec) : 0.0;
}

static BOOL HasAllRequiredSwitches(NSArray<NSString *> *argv) {
    NSSet<NSString *> *argSet = [NSSet setWithArray:argv];
    for (NSString *sw in RequiredSwitches()) {
        if (![argSet containsObject:sw]) {
            return NO;
        }
    }
    return YES;
}

static BOOL IsManagedKeyValueSwitch(NSString *arg) {
    return [arg hasPrefix:@"--force-gpu-mem-available-mb="] ||
           [arg hasPrefix:@"--force-gpu-mem-discardable-limit-mb="] ||
           [arg hasPrefix:@"--skia-resource-cache-limit-mb="];
}

static NSArray<NSString *> *BuildRelaunchExtraArgs(NSArray<NSString *> *origArgv, NSString *bundleId) {
    NSArray<NSString *> *required = RequiredSwitches();
    NSSet<NSString *> *requiredSet = [NSSet setWithArray:required];
    NSMutableArray<NSString *> *out = [NSMutableArray arrayWithArray:required];
    BOOL stripDisableGpu = [bundleId isEqualToString:@"com.google.antigravity"];
    if (origArgv.count > 1) {
        for (NSUInteger i = 1; i < origArgv.count; i++) {
            NSString *a = origArgv[i];
            if ([a hasPrefix:@"-psn_"]) continue;
            if ([a isEqualToString:@"--restart"]) continue;
            if ([requiredSet containsObject:a]) continue;
            if (IsManagedKeyValueSwitch(a)) continue;
            // v4.3: strip legacy --disable-gpu-rasterization so GPU raster stays enabled on relaunch
            if ([a isEqualToString:@"--disable-gpu-rasterization"]) continue;
            if (stripDisableGpu && [a isEqualToString:@"--disable-gpu"]) continue;
            [out addObject:a];
        }
    }
    return out;
}

@interface GuardObserver : NSObject
@property (nonatomic, strong) NSMutableDictionary<NSString *, NSNumber *> *lastRelaunchByKey;
@property (nonatomic, strong) NSMutableSet<NSString *> *handlingKeys;
- (void)inspectRunningApp:(NSRunningApplication *)app reason:(NSString *)reason isStartupScan:(BOOL)isStartupScan;
- (void)scanAllRunningWithReason:(NSString *)reason;
@end

@implementation GuardObserver

- (instancetype)init {
    self = [super init];
    if (self) {
        _lastRelaunchByKey = [NSMutableDictionary dictionary];
        _handlingKeys = [NSMutableSet set];
    }
    return self;
}

- (void)onAppDidLaunch:(NSNotification *)note {
    NSRunningApplication *app = note.userInfo[NSWorkspaceApplicationKey];
    if (!app) return;
    [self inspectRunningApp:app reason:@"NSWorkspaceDidLaunch" isStartupScan:NO];
}

- (void)scanAllRunningWithReason:(NSString *)reason {
    for (NSRunningApplication *app in [[NSWorkspace sharedWorkspace] runningApplications]) {
        [self inspectRunningApp:app reason:reason isStartupScan:YES];
    }
}

- (void)inspectRunningApp:(NSRunningApplication *)app reason:(NSString *)reason isStartupScan:(BOOL)isStartupScan {
    if (app.activationPolicy != NSApplicationActivationPolicyRegular) return;
    NSString *appPath = app.bundleURL.path;
    NSString *bid = app.bundleIdentifier ?: appPath;
    if (!appPath || !bid) return;

    NSString *kind = DetectGuardedAppKind(appPath, app.bundleIdentifier);
    if (!kind) return;

    pid_t pid = app.processIdentifier;
    if (pid <= 0) return;

    NSArray<NSString *> *argv = ReadProcessArgv(pid);
    if (!argv || argv.count == 0) {
        LogMsg(@"[%@][%@:%@] pid=%d: argv unreadable (already exited?)", reason, kind, bid, pid);
        return;
    }

    if (HasAllRequiredSwitches(argv)) {
        LogMsg(@"[%@][%@:%@] pid=%d already has all v4.3 GPU mitigation switches; nothing to do.", reason, kind, bid, pid);
        return;
    }

    double age = ReadProcessAgeSeconds(pid);
    double uptime = ReadSystemUptimeSeconds();
    double maxAge = isStartupScan ? kStartupInterceptAgeSec : kLaunchInterceptAgeSec;
    BOOL freshBootGrace = (isStartupScan && uptime >= 0.0 && uptime <= kFreshBootUptimeSec);

    if (age < 0.0 || (!freshBootGrace && age > maxAge)) {
        LogMsg(@"[%@][%@:%@] pid=%d missing v4.3 switches, but age=%.1fs > %.1fs (uptime=%.0fs); leaving live session untouched.",
               reason, kind, bid, pid, age, maxAge, uptime);
        return;
    }

    CFAbsoluteTime now = CFAbsoluteTimeGetCurrent();
    NSNumber *lastTs = self.lastRelaunchByKey[bid];
    if ([self.handlingKeys containsObject:bid] ||
        (lastTs && (now - lastTs.doubleValue) < kCooldownSec)) {
        LogMsg(@"[%@][%@:%@] pid=%d skipped due to active cooldown.", reason, kind, bid, pid);
        return;
    }

    [self.handlingKeys addObject:bid];
    self.lastRelaunchByKey[bid] = @(now);

    NSArray<NSString *> *relaunchArgs = BuildRelaunchExtraArgs(argv, bid);
    LogMsg(@"[%@][%@:%@] intercepting pid=%d (age=%.2fs, uptime=%.0fs, bootGrace=%d) missing v4.3 switches; restarting cleanly...",
           reason, kind, bid, pid, age, uptime, (int)freshBootGrace);

    if (kill(pid, SIGTERM) == 0) {
        for (int i = 0; i < 100; i++) { // up to 2.5s
            if (kill(pid, 0) != 0) break;
            usleep(25000);
        }
        if (kill(pid, 0) == 0) {
            LogMsg(@"[%@] pid=%d still alive after 2.5s SIGTERM; sending SIGKILL.", bid, pid);
            kill(pid, SIGKILL);
            for (int i = 0; i < 20; i++) {
                if (kill(pid, 0) != 0) break;
                usleep(25000);
            }
        }
    }

    usleep(300000);

    for (int attempt = 1; attempt <= 3; attempt++) {
        NSTask *task = [[NSTask alloc] init];
        task.executableURL = [NSURL fileURLWithPath:@"/usr/bin/open"];
        NSMutableArray<NSString *> *openArgs = [NSMutableArray arrayWithObjects:@"-a", appPath, @"--args", nil];
        [openArgs addObjectsFromArray:relaunchArgs];
        task.arguments = openArgs;

        NSError *err = nil;
        if ([task launchAndReturnError:&err]) {
            [task waitUntilExit];
            if (task.terminationStatus == 0) {
                LogMsg(@"[%@:%@] relaunched %@ (attempt %d) with args: %@ (open exit=0)",
                       kind, bid, appPath, attempt, [relaunchArgs componentsJoinedByString:@" "]);
                break;
            }
            LogMsg(@"[%@] relaunch attempt %d for %@ exited with %d; retrying...", bid, attempt, appPath, task.terminationStatus);
        } else {
            LogMsg(@"[%@] relaunch attempt %d failed for %@: %@", bid, attempt, appPath, err);
        }
        usleep(500000);
    }

    [self.handlingKeys removeObject:bid];
}

@end

static int RunScanApps(void) {
    NSFileManager *fm = [NSFileManager defaultManager];
    NSArray<NSString *> *entries = [[fm contentsOfDirectoryAtPath:@"/Applications" error:nil]
                                    sortedArrayUsingSelector:@selector(localizedStandardCompare:)];
    int matched = 0;
    for (NSString *name in entries) {
        if (![name hasSuffix:@".app"]) continue;
        NSString *path = [@"/Applications" stringByAppendingPathComponent:name];
        NSBundle *b = [NSBundle bundleWithPath:path];
        NSString *bid = b.bundleIdentifier ?: @"(unknown)";
        NSString *kind = DetectGuardedAppKind(path, b.bundleIdentifier);
        if (kind) {
            matched++;
            printf("[GUARD:%-8s] %s (%s)\n", kind.UTF8String, name.UTF8String, bid.UTF8String);
        }
    }
    printf("Total auto-detected guarded apps in /Applications: %d\n", matched);
    return 0;
}

static int RunSelfTest(void) {
    NSArray<NSString *> *selfArgv = ReadProcessArgv(getpid());
    double selfAge = ReadProcessAgeSeconds(getpid());
    double uptime = ReadSystemUptimeSeconds();
    if (!selfArgv || selfArgv.count < 2 || selfAge < 0.0 || selfAge > 60.0 || uptime < 0.0) {
        fprintf(stderr, "SELFTEST FAIL: argv/age/uptime check failed\n");
        return 1;
    }
    if (RequiredSwitches().count != 7 ||
        [RequiredSwitches() containsObject:@"--disable-gpu-rasterization"]) {
        fprintf(stderr, "SELFTEST FAIL: v4.3 must have 7 switches and NOT disable GPU rasterization\n");
        return 1;
    }
    if (DetectGuardedAppKind(@"/Applications/OBS.app", @"com.obsproject.obs-studio") != nil) {
        fprintf(stderr, "SELFTEST FAIL: OBS.app must be excluded\n");
        return 1;
    }
    if (DetectGuardedAppKind(@"/System/Applications/Safari.app", @"com.apple.Safari") != nil) {
        fprintf(stderr, "SELFTEST FAIL: Safari.app must be excluded\n");
        return 1;
    }
    if (DetectGuardedAppKind(@"/Applications/Antigravity.app/Contents/Frameworks/Antigravity Helper.app", @"com.google.antigravity.helper") != nil) {
        fprintf(stderr, "SELFTEST FAIL: nested helper must be excluded\n");
        return 1;
    }
    if (![DetectGuardedAppKind(@"/Applications/Antigravity.app", @"com.google.antigravity") isEqualToString:@"electron"]) {
        fprintf(stderr, "SELFTEST FAIL: Antigravity.app should detect as electron\n");
        return 1;
    }
    // Verify raw Chromium detection on Edge (independent of user exclude.txt)
    if (![DetectGuardedAppKindInternal(@"/Applications/Microsoft Edge.app", @"com.microsoft.edgemac", NO) isEqualToString:@"chromium"]) {
        fprintf(stderr, "SELFTEST FAIL: Microsoft Edge.app raw bundle should detect as chromium\n");
        return 1;
    }
    BOOL edgeUserExcluded = [LoadExcludedBundleIds() containsObject:@"com.microsoft.edgemac"];
    NSString *edgeEffective = DetectGuardedAppKind(@"/Applications/Microsoft Edge.app", @"com.microsoft.edgemac");
    if (edgeUserExcluded && edgeEffective != nil) {
        fprintf(stderr, "SELFTEST FAIL: Microsoft Edge.app is in exclude.txt and must be skipped\n");
        return 1;
    }
    if (!edgeUserExcluded && ![edgeEffective isEqualToString:@"chromium"]) {
        fprintf(stderr, "SELFTEST FAIL: Microsoft Edge.app should detect as chromium when not excluded\n");
        return 1;
    }
    if (![DetectGuardedAppKind(@"/Applications/Quark.app", @"com.quark.desktop") isEqualToString:@"chromium"]) {
        fprintf(stderr, "SELFTEST FAIL: Quark.app should detect as chromium\n");
        return 1;
    }
    // Verify deduplication of managed switches and stripping of legacy --disable-gpu-rasterization
    NSArray<NSString *> *dedup = BuildRelaunchExtraArgs(@[
        @"/Applications/Antigravity.app/Contents/MacOS/Antigravity",
        @"--disable-gpu-rasterization",
        @"--force-gpu-mem-available-mb=1024",
        @"--disable-gpu",
        @"--user-flag"
    ], @"com.google.antigravity");
    if (!HasAllRequiredSwitches(dedup) ||
        [dedup containsObject:@"--disable-gpu-rasterization"] ||
        [dedup containsObject:@"--force-gpu-mem-available-mb=1024"] ||
        [dedup containsObject:@"--disable-gpu"] ||
        ![dedup containsObject:@"--user-flag"]) {
        fprintf(stderr, "SELFTEST FAIL: BuildRelaunchExtraArgs deduplication/strip failed\n");
        return 1;
    }
    printf("SELFTEST OK: selfArgc=%lu uptime=%.0fs switches=%lu (Antigravity=electron Edge=%s Quark=chromium OBS=excluded gpuraster=enabled dedup=ok)\n",
           (unsigned long)selfArgv.count, uptime, (unsigned long)RequiredSwitches().count,
           edgeUserExcluded ? "excluded-by-user" : "chromium");
    return 0;
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        for (int i = 1; i < argc; i++) {
            if (strcmp(argv[i], "--selftest") == 0) return RunSelfTest();
            if (strcmp(argv[i], "--scan-apps") == 0) return RunScanApps();
        }

        GuardObserver *obs = [[GuardObserver alloc] init];
        NSNotificationCenter *nc = [[NSWorkspace sharedWorkspace] notificationCenter];
        [nc addObserver:obs
               selector:@selector(onAppDidLaunch:)
                   name:NSWorkspaceDidLaunchApplicationNotification
                 object:nil];

        LogMsg(@"started v4.3 auto-detect+gpuraster+gpumemcap (pid=%d, uptime=%.0fs, startupMaxAge=%.0fs, bootGrace=%.0fs, switches=%@).",
               getpid(), ReadSystemUptimeSeconds(), kStartupInterceptAgeSec, kFreshBootUptimeSec,
               [RequiredSwitches() componentsJoinedByString:@" "]);

        [obs scanAllRunningWithReason:@"StartupScan"];

        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(3 * NSEC_PER_SEC)),
                       dispatch_get_main_queue(), ^{
            [obs scanAllRunningWithReason:@"StartupScanDelayed"];
        });

        [[NSRunLoop mainRunLoop] run];
    }
    return 0;
}
