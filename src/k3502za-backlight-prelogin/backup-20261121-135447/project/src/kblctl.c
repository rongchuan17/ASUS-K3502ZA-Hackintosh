// kblctl — command-line control for K3502ZABacklight.kext.
//
//   kblctl status                 DSTS readback
//   kblctl level N                0=off, 1=low, 2=mid, 3=high (DEVS 0x80|N)
//   kblctl on                     level 2
//   kblctl off                    level 0
//   kblctl events [-n seconds]    watch ATK hotkey events (Fn+F7 diagnosis)
//   kblctl wait [-t seconds]      wait until the kext service appears
//
// When run as root (sudo), talks to K3502ZABacklight.kext directly.
// When run as a normal admin user, talks to the root LaunchDaemon kbl_helper
// via /var/run/k3502za-backlight.sock.
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

static const char *kServiceName = "K3502ZABacklight";
static const char *kSockPath = "/var/run/k3502za-backlight.sock";

static io_service_t findService(void) {
    return IOServiceGetMatchingService(kIOMasterPortDefault,
                                       IOServiceMatching(kServiceName));
}

static CFNumberRef cfNumber(uint32_t v) {
    return CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &v);
}

static kern_return_t sendCommand(io_service_t svc, CFStringRef command,
                                 uint32_t level, int hasLevel) {
    CFMutableDictionaryRef d = CFDictionaryCreateMutable(
        kCFAllocatorDefault, 2, &kCFTypeDictionaryKeyCallBacks,
        &kCFTypeDictionaryValueCallBacks);
    if (!d) return kIOReturnNoMemory;
    CFDictionarySetValue(d, CFSTR("Command"), command);
    if (hasLevel) {
        CFNumberRef n = cfNumber(level);
        CFDictionarySetValue(d, CFSTR("Level"), n);
        CFRelease(n);
    }
    kern_return_t kr = IORegistryEntrySetCFProperties(svc, d);
    CFRelease(d);
    return kr;
}

static const char *levelName(uint32_t lv) {
    return lv == 0 ? "off" : lv == 1 ? "low" : lv == 2 ? "mid" : "high";
}

static void printState(io_service_t svc) {
    CFTypeRef prop = IORegistryEntryCreateCFProperty(
        svc, CFSTR("BacklightState"), kCFAllocatorDefault, 0);
    if (!prop || CFGetTypeID(prop) != CFDictionaryGetTypeID()) {
        fprintf(stderr, "kblctl: no BacklightState property\n");
        if (prop) CFRelease(prop);
        exit(1);
    }
    CFDictionaryRef d = (CFDictionaryRef)prop;
    uint32_t raw = 0, level = 0, setResult = 0;
    CFTypeRef v;
    if ((v = CFDictionaryGetValue(d, CFSTR("RawStatus"))) &&
        CFGetTypeID(v) == CFNumberGetTypeID())
        CFNumberGetValue((CFNumberRef)v, kCFNumberSInt32Type, &raw);
    if ((v = CFDictionaryGetValue(d, CFSTR("Level"))) &&
        CFGetTypeID(v) == CFNumberGetTypeID())
        CFNumberGetValue((CFNumberRef)v, kCFNumberSInt32Type, &level);
    if ((v = CFDictionaryGetValue(d, CFSTR("SetResult"))) &&
        CFGetTypeID(v) == CFNumberGetTypeID())
        CFNumberGetValue((CFNumberRef)v, kCFNumberSInt32Type, &setResult);
    printf("RawStatus = 0x%08X\n", raw);
    printf("Level     = %u (%s)\n", level, levelName(level));
    if (CFDictionaryContainsKey(d, CFSTR("SetResult")))
        printf("SetResult = 0x%08X\n", setResult);
    CFRelease(prop);
}

static int talkToHelper(const char *cmd) {
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) return -1;
    struct sockaddr_un addr;
    memset(&addr, 0, sizeof(addr));
    addr.sun_family = AF_UNIX;
    strncpy(addr.sun_path, kSockPath, sizeof(addr.sun_path) - 1);
    if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
        close(fd);
        return -1;
    }
    char line[64];
    int len = snprintf(line, sizeof(line), "%s\n", cmd);
    if (write(fd, line, (size_t)len) != len) {
        close(fd);
        return -1;
    }
    char buf[160];
    ssize_t n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0) return -1;
    buf[n] = '\0';
    while (n > 0 && (buf[n - 1] == '\n' || buf[n - 1] == '\r')) buf[--n] = '\0';

    if (strncmp(buf, "OK ", 3) == 0) {
        unsigned kext = 0, lv = 0, raw = 0, on = 0, saved = 2;
        if (sscanf(buf + 3, "kext=%u level=%u raw=0x%x on=%u saved=%u",
                   &kext, &lv, &raw, &on, &saved) >= 2) {
            if (!kext) {
                fprintf(stderr, "kblctl: kbl_helper is running, but %s.kext is NOT loaded on this boot\n",
                        kServiceName);
                return 1;
            }
            printf("RawStatus = 0x%08X\n", raw);
            printf("Level     = %u (%s)\n", lv, levelName(lv));
            return 0;
        }
    }
    fprintf(stderr, "kblctl: helper returned: %s\n", buf);
    return 1;
}

static void watchEvents(io_service_t svc, double seconds) {
    uint32_t lastSeq = 0;
    CFTypeRef v = IORegistryEntryCreateCFProperty(
        svc, CFSTR("AtkEventSeq"), kCFAllocatorDefault, 0);
    if (v && CFGetTypeID(v) == CFNumberGetTypeID())
        CFNumberGetValue((CFNumberRef)v, kCFNumberSInt32Type, &lastSeq);
    if (v) CFRelease(v);
    printf("Watching ATK events for %.0f s (press Fn+F7) ...\n", seconds);
    const double deadline = CFAbsoluteTimeGetCurrent() + seconds;
    while (CFAbsoluteTimeGetCurrent() < deadline) {
        usleep(100000);
        uint32_t seq = 0, code = 0;
        uint64_t ts = 0;
        v = IORegistryEntryCreateCFProperty(svc, CFSTR("AtkEventSeq"),
                                            kCFAllocatorDefault, 0);
        if (v && CFGetTypeID(v) == CFNumberGetTypeID())
            CFNumberGetValue((CFNumberRef)v, kCFNumberSInt32Type, &seq);
        if (v) CFRelease(v);
        if (seq == lastSeq) continue;
        lastSeq = seq;
        v = IORegistryEntryCreateCFProperty(svc, CFSTR("AtkEventCode"),
                                            kCFAllocatorDefault, 0);
        if (v && CFGetTypeID(v) == CFNumberGetTypeID())
            CFNumberGetValue((CFNumberRef)v, kCFNumberSInt32Type, &code);
        if (v) CFRelease(v);
        v = IORegistryEntryCreateCFProperty(svc, CFSTR("AtkEventTimeNS"),
                                            kCFAllocatorDefault, 0);
        if (v && CFGetTypeID(v) == CFNumberGetTypeID())
            CFNumberGetValue((CFNumberRef)v, kCFNumberSInt64Type, &ts);
        if (v) CFRelease(v);
        printf("event code=0x%02X ts=%llu\n", code, (unsigned long long)ts);
    }
}

static void printHelp(void) {
    printf("usage: kblctl status\n"
           "       kblctl level N        (0=off 1=low 2=mid 3=high)\n"
           "       kblctl on | off\n"
           "       kblctl events [-n seconds]\n"
           "       kblctl wait [-t seconds]\n");
}

int main(int argc, char **argv) {
    if (argc < 2) {
        printHelp();
        return 1;
    }
    if (!strcmp(argv[1], "--help") || !strcmp(argv[1], "-h")) {
        printHelp();
        return 0;
    }
    if (!strcmp(argv[1], "wait")) {
        double t = 30.0;
        for (int i = 2; i < argc; ++i) {
            if (!strcmp(argv[i], "-t") && i + 1 < argc) t = atof(argv[++i]);
        }
        const double deadline = CFAbsoluteTimeGetCurrent() + t;
        while (CFAbsoluteTimeGetCurrent() < deadline) {
            io_service_t svc = findService();
            if (svc) {
                IOObjectRelease(svc);
                printf("service ready\n");
                return 0;
            }
            usleep(250000);
        }
        fprintf(stderr, "kblctl: service %s did not appear in %.0f s\n",
                kServiceName, t);
        return 1;
    }

    // Non-root fast path through root LaunchDaemon kbl_helper.
    if (geteuid() != 0 && strcmp(argv[1], "events") != 0) {
        char cmd[32] = {0};
        if (!strcmp(argv[1], "status")) {
            snprintf(cmd, sizeof(cmd), "STATUS");
        } else if (!strcmp(argv[1], "on")) {
            snprintf(cmd, sizeof(cmd), "SET 2");
        } else if (!strcmp(argv[1], "off")) {
            snprintf(cmd, sizeof(cmd), "SET 0");
        } else if (!strcmp(argv[1], "level") && argc >= 3) {
            char *end = NULL;
            long n = strtol(argv[2], &end, 0);
            if (!end || *end != '\0' || n < 0 || n > 3) {
                fprintf(stderr, "kblctl: level must be 0..3\n");
                return 1;
            }
            snprintf(cmd, sizeof(cmd), "SET %ld", n);
        }
        if (cmd[0]) {
            int hr = talkToHelper(cmd);
            if (hr >= 0) return hr;
        }
    }

    io_service_t svc = findService();
    if (!svc) {
        fprintf(stderr, "kblctl: service %s not found (kext not loaded?)\n",
                kServiceName);
        return 1;
    }

    int rc = 0;
    if (!strcmp(argv[1], "status")) {
        kern_return_t kr = sendCommand(svc, CFSTR("get-status"), 0, 0);
        if (kr != kIOReturnSuccess) {
            fprintf(stderr, "kblctl: get-status failed 0x%x (run as root or start kbl_helper)\n", kr);
            rc = 1;
        } else {
            printState(svc);
        }
    } else if (!strcmp(argv[1], "level")) {
        if (argc < 3) { rc = 1; }
        else {
            long n = strtol(argv[2], NULL, 0);
            if (n < 0 || n > 3) {
                fprintf(stderr, "kblctl: level must be 0..3\n");
                rc = 1;
            } else {
                kern_return_t kr = sendCommand(svc, CFSTR("set-level"),
                                               (uint32_t)n, 1);
                if (kr != kIOReturnSuccess) {
                    fprintf(stderr, "kblctl: set-level failed 0x%x\n", kr);
                    rc = 1;
                } else {
                    printState(svc);
                }
            }
        }
    } else if (!strcmp(argv[1], "on")) {
        kern_return_t kr = sendCommand(svc, CFSTR("set-level"), 2, 1);
        if (kr != kIOReturnSuccess) rc = 1;
        else printState(svc);
    } else if (!strcmp(argv[1], "off")) {
        kern_return_t kr = sendCommand(svc, CFSTR("set-level"), 0, 1);
        if (kr != kIOReturnSuccess) rc = 1;
        else printState(svc);
    } else if (!strcmp(argv[1], "events")) {
        double t = 20.0;
        for (int i = 2; i < argc; ++i) {
            if (!strcmp(argv[i], "-n") && i + 1 < argc) t = atof(argv[++i]);
        }
        watchEvents(svc, t);
    } else {
        printHelp();
        rc = 1;
    }
    IOObjectRelease(svc);
    return rc;
}
