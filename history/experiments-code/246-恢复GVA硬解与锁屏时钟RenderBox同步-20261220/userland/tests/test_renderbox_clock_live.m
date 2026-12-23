#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>
#import <Metal/Metal.h>
#import <dlfcn.h>
#import <objc/runtime.h>
#import <stdio.h>
#import <stdint.h>

typedef void (*get_v49_fn)(uint64_t *, uint64_t *, uint64_t *, uint64_t *, uint64_t *, uint64_t *, int *, int *);
typedef void (*get_v410_fn)(uint64_t *, uint64_t *);

int main(void) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) { fprintf(stderr, "NO MTLDevice\n"); return 2; }

        dlopen("/System/Library/PrivateFrameworks/LoginUIKit.framework/LoginUIKit", RTLD_NOW);
        Class vcCls = NSClassFromString(@"LUI2BigTimeViewController");
        NSViewController *vc = [[vcCls alloc] init];
        NSWindow *win = [[NSWindow alloc] initWithContentRect:NSMakeRect(-5000, -5000, 800, 300)
                                                    styleMask:NSWindowStyleMaskBorderless
                                                      backing:NSBackingStoreBuffered
                                                        defer:NO];
        NSView *v = [vc view];
        v.frame = NSMakeRect(0, 0, 800, 300);
        win.contentView = v;
        [win orderBack:nil];
        [v layoutSubtreeIfNeeded];
        [v displayIfNeeded];
        [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.3]];

        Ivar iv2 = class_getInstanceVariable(vcCls, "_glassTextView");
        id gv = object_getIvar(vc, iv2);
        [gv performSelector:@selector(setDate:) withObject:[NSDate dateWithTimeIntervalSinceNow:60]];
        [v layoutSubtreeIfNeeded];
        [v displayIfNeeded];
        [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.5]];

        get_v49_fn fv49 = (get_v49_fn)dlsym(RTLD_DEFAULT, "v9hdr10sync_get_v49_stats");
        get_v410_fn fv410 = (get_v410_fn)dlsym(RTLD_DEFAULT, "v9hdr10sync_get_v410_stats");
        Dl_info dli = {0};
        if (fv410) dladdr((void *)fv410, &dli);
        else if (fv49) dladdr((void *)fv49, &dli);

        uint64_t cgw=0, cgs=0, su=0, ss=0, pd=0, pdw=0, rbw=0, rbs=0;
        int pi=0, di=0;
        if (fv49) fv49(&cgw, &cgs, &su, &ss, &pd, &pdw, &pi, &di);
        if (fv410) fv410(&rbw, &rbs);

        printf("clock_renderbox_live: lib=%s has_v410=%d cg_w=%llu cg_sk=%llu rb_w=%llu rb_sk=%llu\n",
               dli.dli_fname ? dli.dli_fname : "(none)", fv410 != NULL ? 1 : 0,
               (unsigned long long)cgw, (unsigned long long)cgs,
               (unsigned long long)rbw, (unsigned long long)rbs);
        return 0;
    }
}
