#import <Foundation/Foundation.h>
#import <dlfcn.h>
#import <stdio.h>
#import <string.h>

typedef int (*SetAuthorizationForBundle)(CFStringRef service, CFBundleRef bundle);

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 2) return 64;
        void *framework = dlopen(
            "/System/Library/PrivateFrameworks/TCC.framework/Versions/A/TCC",
            RTLD_LAZY | RTLD_LOCAL
        );
        if (!framework) {
            fprintf(stderr, "Unable to open TCC framework: %s\n", dlerror());
            return 1;
        }
        SetAuthorizationForBundle grant = (SetAuthorizationForBundle)dlsym(
            framework, "TCCAccessSetForBundle"
        );
        if (!grant) {
            fputs("TCCAccessSetForBundle unavailable.\n", stderr);
            return 1;
        }
        if (strcmp(argv[1], "--check") == 0) {
            puts("TCCAccessSetForBundle is available.");
            return 0;
        }

        NSDictionary<NSString *, NSString *> *apps = @{
            @"ru.keepcoder.Telegram": @"/Applications/Telegram.app",
            @"com.tencent.xinWeChat": @"/Applications/WeChat.app",
            @"com.openai.codex": @"/Applications/ChatGPT.app"
        };
        NSString *identifier = [NSString stringWithUTF8String:argv[1]];
        NSString *path = apps[identifier];
        if (!path) return 64;
        NSURL *url = [NSURL fileURLWithPath:path isDirectory:YES];
        CFBundleRef bundle = CFBundleCreate(kCFAllocatorDefault, (__bridge CFURLRef)url);
        if (!bundle || ![identifier isEqualToString:(__bridge NSString *)CFBundleGetIdentifier(bundle)]) {
            if (bundle) CFRelease(bundle);
            fputs("App identity does not match the expected bundle.\n", stderr);
            return 1;
        }
        int accepted = grant(CFSTR("kTCCServiceMicrophone"), bundle);
        CFRelease(bundle);
        printf("%s: TCC set result %d\n", argv[1], accepted);
        return accepted ? 0 : 1;
    }
}
