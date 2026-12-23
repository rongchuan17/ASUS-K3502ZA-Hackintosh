#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/hid/IOHIDUsageTables.h>
#include <IOKit/hidsystem/IOHIDEventSystemClient.h>
#include <IOKit/hidsystem/IOHIDServiceClient.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <syslog.h>
#include <unistd.h>

typedef struct {
    int64_t source;
    int64_t destination;
} KeyMapping;

static const KeyMapping functionKeys[] = {
    {0x70000003a, 0xc000000e2}, // F1 mute
    {0x70000003b, 0xc000000ea}, // F2 volume down
    {0x70000003c, 0xc000000e9}, // F3 volume up
    {0x70000003d, 0xc00000070}, // F4 display brightness down
    {0x70000003e, 0xc0000006f}, // F5 display brightness up
};

static IOHIDEventSystemClientRef client;

static bool isFunctionKeyMapping(CFTypeRef value)
{
    if (CFGetTypeID(value) != CFDictionaryGetTypeID()) return false;
    CFTypeRef number = CFDictionaryGetValue(value, CFSTR("HIDKeyboardModifierMappingSrc"));
    int64_t source = 0;
    if (number == NULL || CFGetTypeID(number) != CFNumberGetTypeID() ||
        !CFNumberGetValue(number, kCFNumberSInt64Type, &source)) return false;
    return source >= functionKeys[0].source && source <= functionKeys[4].source;
}

static CFArrayRef mergedMappings(CFArrayRef previous)
{
    CFMutableArrayRef mappings = CFArrayCreateMutable(NULL, 0, &kCFTypeArrayCallBacks);
    if (mappings == NULL) return NULL;
    if (previous != NULL) {
        for (CFIndex i = 0; i < CFArrayGetCount(previous); ++i) {
            CFTypeRef entry = CFArrayGetValueAtIndex(previous, i);
            if (!isFunctionKeyMapping(entry)) CFArrayAppendValue(mappings, entry);
        }
    }
    for (size_t i = 0; i < sizeof(functionKeys) / sizeof(functionKeys[0]); ++i) {
        CFNumberRef source = CFNumberCreate(NULL, kCFNumberSInt64Type, &functionKeys[i].source);
        CFNumberRef destination = CFNumberCreate(NULL, kCFNumberSInt64Type, &functionKeys[i].destination);
        const void *keys[] = {CFSTR("HIDKeyboardModifierMappingSrc"), CFSTR("HIDKeyboardModifierMappingDst")};
        const void *values[] = {source, destination};
        CFDictionaryRef entry = NULL;
        if (source != NULL && destination != NULL) {
            entry = CFDictionaryCreate(NULL, keys, values, 2,
                &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
        }
        if (source != NULL) CFRelease(source);
        if (destination != NULL) CFRelease(destination);
        if (entry == NULL) {
            CFRelease(mappings);
            return NULL;
        }
        CFArrayAppendValue(mappings, entry);
        CFRelease(entry);
    }
    return mappings;
}

static bool synchronizeMappings(bool checkOnly)
{
    if (client == NULL) client = IOHIDEventSystemClientCreateSimpleClient(NULL);
    if (client == NULL) return false;
    CFArrayRef services = IOHIDEventSystemClientCopyServices(client);
    if (services == NULL) {
        CFRelease(client);
        client = NULL;
        return false;
    }
    unsigned keyboards = 0;
    bool valid = true;
    for (CFIndex i = 0; i < CFArrayGetCount(services); ++i) {
        IOHIDServiceClientRef service = (IOHIDServiceClientRef)CFArrayGetValueAtIndex(services, i);
        if (!IOHIDServiceClientConformsTo(service, kHIDPage_GenericDesktop, kHIDUsage_GD_Keyboard)) continue;
        ++keyboards;
        CFTypeRef previous = IOHIDServiceClientCopyProperty(service, CFSTR("UserKeyMapping"));
        if (previous != NULL && CFGetTypeID(previous) != CFArrayGetTypeID()) {
            CFRelease(previous);
            valid = false;
            continue;
        }
        CFArrayRef desired = mergedMappings(previous);
        bool matches = desired != NULL && previous != NULL && CFEqual(previous, desired);
        if (!matches && !checkOnly && desired != NULL) {
            matches = IOHIDServiceClientSetProperty(service, CFSTR("UserKeyMapping"), desired);
            syslog(matches ? LOG_NOTICE : LOG_ERR, "F1-F5 mapping applied=%d", matches);
        }
        if (desired != NULL) CFRelease(desired);
        if (previous != NULL) CFRelease(previous);
        valid = valid && matches;
    }
    CFRelease(services);
    if (checkOnly) printf("Keyboard services: %u; F1-F5 mappings valid: %s\n", keyboards, valid && keyboards ? "yes" : "no");
    return keyboards > 0 && valid;
}

static void refreshMappings(CFRunLoopTimerRef timer, void *context)
{
    (void)timer; (void)context;
    synchronizeMappings(false);
}

int main(int argc, const char *argv[])
{
    if (argc == 2 && strcmp(argv[1], "--check") == 0) return synchronizeMappings(true) ? 0 : 1;
    if (argc != 1 || geteuid() != 0) {
        fprintf(stderr, "Usage: %s [--check]; the system service runs as root.\n", argv[0]);
        return 1;
    }
    openlog("K3502ZASystemHotkeys", LOG_PID, LOG_USER);
    synchronizeMappings(false);
    CFRunLoopTimerContext context = {0};
    CFRunLoopTimerRef timer = CFRunLoopTimerCreate(NULL, CFAbsoluteTimeGetCurrent() + 1,
        1, 0, 0, refreshMappings, &context);
    if (timer == NULL) return 1;
    CFRunLoopAddTimer(CFRunLoopGetCurrent(), timer, kCFRunLoopDefaultMode);
    CFRunLoopRun();
    return 0;
}
