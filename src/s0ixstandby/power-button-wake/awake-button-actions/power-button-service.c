#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <IOKit/IOMessage.h>
#include <errno.h>
#include <spawn.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <syslog.h>
#include <sys/wait.h>
#include <unistd.h>

static IONotificationPortRef notificationPort;
static io_service_t observedService;
static io_object_t interestNotification;
static uint32_t previousRequest;
extern char **environ;

static uint32_t shutdownRequestCount(io_service_t service)
{
    uint32_t count = 0;
    CFTypeRef value = IORegistryEntryCreateCFProperty(
        service, CFSTR("Awake power button shutdown requests"), kCFAllocatorDefault, 0);
    if (value != NULL) {
        if (CFGetTypeID(value) == CFNumberGetTypeID()) {
            CFNumberGetValue(value, kCFNumberSInt32Type, &count);
        }
        CFRelease(value);
    }
    return count;
}

static int requestShutdown(void)
{
    pid_t child = 0;
    char *const arguments[] = {"/sbin/shutdown", "-h", "now", NULL};
    int result = posix_spawn(&child, arguments[0], NULL, NULL, arguments, environ);
    if (result != 0) {
        return result;
    }
    int status = 0;
    while (waitpid(child, &status, 0) < 0) {
        if (errno != EINTR) {
            return errno;
        }
    }
    return WIFEXITED(status) && WEXITSTATUS(status) == 0 ? 0 : EIO;
}

static void serviceChanged(void *context, io_service_t service, natural_t message, void *argument)
{
    (void)context;
    (void)argument;
    if (message == kIOMessageServiceIsTerminated) {
        IOObjectRelease(interestNotification);
        interestNotification = IO_OBJECT_NULL;
        IOObjectRelease(observedService);
        observedService = IO_OBJECT_NULL;
        return;
    }
    if (message != kIOMessageServicePropertyChange) {
        return;
    }
    uint32_t count = shutdownRequestCount(service);
    if (count == previousRequest) {
        return;
    }
    previousRequest = count;
    int result = requestShutdown();
    syslog(result == 0 ? LOG_NOTICE : LOG_ERR,
           "Power button shutdown request %u, system shutdown status %d", count, result);
}

static void serviceMatched(void *context, io_iterator_t iterator)
{
    (void)context;
    io_service_t service;
    while ((service = IOIteratorNext(iterator)) != IO_OBJECT_NULL) {
        if (observedService != IO_OBJECT_NULL) {
            IOObjectRelease(service);
            continue;
        }
        previousRequest = shutdownRequestCount(service);
        kern_return_t result = IOServiceAddInterestNotification(
            notificationPort, service, kIOGeneralInterest, serviceChanged, NULL, &interestNotification);
        if (result != KERN_SUCCESS) {
            syslog(LOG_ERR, "Cannot observe power button requests, IOKit status 0x%x", result);
            IOObjectRelease(service);
            continue;
        }
        observedService = service;
        syslog(LOG_NOTICE, "Observing S0ixStandby power button requests");
    }
}

int main(int argc, const char *argv[])
{
    if (geteuid() != 0) {
        fprintf(stderr, "The power button service must run as root.\n");
        return 1;
    }
    if (argc == 2 && strcmp(argv[1], "--check") == 0) {
        int result = access("/sbin/shutdown", X_OK);
        printf("System shutdown command available: %s\n", result == 0 ? "yes" : "no");
        return result == 0 ? 0 : 1;
    }
    if (argc != 1) {
        fprintf(stderr, "Usage: %s [--check]\n", argv[0]);
        return 2;
    }
    openlog("K3502ZAPowerButton", LOG_PID, LOG_USER);
    notificationPort = IONotificationPortCreate(kIOMainPortDefault);
    if (notificationPort == NULL) {
        return 1;
    }
    CFRunLoopAddSource(CFRunLoopGetCurrent(), IONotificationPortGetRunLoopSource(notificationPort),
                       kCFRunLoopDefaultMode);
    io_iterator_t iterator = IO_OBJECT_NULL;
    kern_return_t result = IOServiceAddMatchingNotification(
        notificationPort, kIOFirstMatchNotification, IOServiceMatching("S0ixStandby"),
        serviceMatched, NULL, &iterator);
    if (result != KERN_SUCCESS) {
        IONotificationPortDestroy(notificationPort);
        return 1;
    }
    serviceMatched(NULL, iterator);
    CFRunLoopRun();
    return 0;
}
