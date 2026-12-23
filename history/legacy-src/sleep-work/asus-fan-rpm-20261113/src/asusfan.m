#import <Foundation/Foundation.h>
#import <IOKit/IOKitLib.h>
#include <unistd.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>

static void usage(void) {
    puts("asusfan status          Read current factory preset and firmware fan telemetry\n"
         "asusfan telemetry       Sample EC tachometer and firmware fan fields\n"
         "asusfan control-readback Read factory fan duty and control registers\n"
         "asusfan snapshot        Read cached state without any driver command\n"
         "asusfan boost SECONDS   Temporarily select factory performance preset (30..600 awake seconds)\n"
         "asusfan restore         Restore the preset saved by this driver's active boost\n"
         "asusfan watch SECONDS   Refresh status every 2 seconds (2..600 seconds)\n"
         "Changing presets and refreshing telemetry require sudo.\n"
         "The driver must already be loaded; this tool never installs or loads it.");
}
static bool parseSeconds(const char *s, unsigned minimum, unsigned maximum, unsigned *out) {
    if (!s || !*s) return false;
    for (const char *p=s; *p; ++p) if (*p<'0' || *p>'9') return false;
    errno=0; char *end=NULL; unsigned long n=strtoul(s,&end,10);
    if (errno || !end || *end || n<minimum || n>maximum) return false;
    *out=(unsigned)n; return true;
}
static NSDictionary *state(io_service_t service, CFStringRef property) {
    CFTypeRef p=IORegistryEntryCreateCFProperty(service,property,kCFAllocatorDefault,0);
    if (!p) return nil;
    id object=CFBridgingRelease(p);
    return [object isKindOfClass:[NSDictionary class]] ? object : nil;
}
static void printState(io_service_t service, CFStringRef property) {
    NSMutableDictionary *s=[state(service,property) mutableCopy];
    if (!s) { fputs("Driver state is unavailable.\n",stderr); return; }
    // This firmware source returned 14 even with clearly audible fan changes.
    // Preserve it as a diagnostic value, never present it as validated RPM.
    if ([s[@"Build"] isEqualToString:@"k35fan-v1-factory-lease"] ||
        [s[@"Build"] isEqualToString:@"k35fan-v1.1-raw-telemetry"]) {
        if (s[@"CPUFanRPM"]) s[@"UnvalidatedFirmwareFanValue"]=s[@"CPUFanRPM"];
        [s removeObjectForKey:@"CPUFanRPM"];
        s[@"FanTelemetryStatus"]=@"RPM unavailable: firmware value is not validated";
    }
    NSError *error=nil;
    NSData *json=[NSJSONSerialization dataWithJSONObject:s options:NSJSONWritingPrettyPrinted|NSJSONWritingSortedKeys error:&error];
    if (json) { fwrite(json.bytes,1,json.length,stdout); putchar('\n'); }
}
int main(int argc,const char **argv) {
    @autoreleasepool {
        const char *command=argc>1 ? argv[1] : "status";
        if (!strcmp(command,"--help") || !strcmp(command,"-h")) { usage(); return 0; }
        bool boost=!strcmp(command,"boost"), restore=!strcmp(command,"restore");
        bool status=!strcmp(command,"status"), watch=!strcmp(command,"watch");
        bool snapshot=!strcmp(command,"snapshot");
        bool telemetry=!strcmp(command,"telemetry");
        bool controlReadback=!strcmp(command,"control-readback");
        unsigned seconds=0;
        if ((!boost&&!restore&&!status&&!watch&&!snapshot&&!telemetry&&!controlReadback) ||
            ((boost||watch) ? argc!=3 : argc>2) ||
            (boost && !parseSeconds(argv[2],30,600,&seconds)) ||
            (watch && !parseSeconds(argv[2],2,600,&seconds))) {
            usage(); return 2;
        }
        if ((boost||restore||watch||telemetry||controlReadback) && geteuid()!=0) {
            fputs("Run this command with sudo. No request was sent.\n",stderr); return 3;
        }
        io_service_t service=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("AsusK35FanControl"));
        if (!service) { fputs("AsusK35FanControl is not loaded or did not match this firmware.\n",stderr); return 4; }
        unsigned iterations=watch ? (seconds+1)/2 : 1;
        int exitCode=0;
        CFStringRef property=CFSTR("State");
        if (telemetry) property=CFSTR("RawFanTelemetry");
        if (controlReadback) property=CFSTR("FanControlReadback");
        for (unsigned i=0;i<iterations;++i) {
            NSString *operation=(watch||status||snapshot) ? @"status" : [NSString stringWithUTF8String:command];
            NSMutableDictionary *request=[@{@"Command":operation} mutableCopy];
            if (boost) request[@"Seconds"]=@(seconds);
            if (snapshot) {
                // Deliberately do not call IORegistryEntrySetCFProperties.
            } else if (geteuid()==0) {
                kern_return_t r=IORegistryEntrySetCFProperties(service,(__bridge CFTypeRef)request);
                if (r!=KERN_SUCCESS) {
                    fprintf(stderr,"Request failed: 0x%08x; inspect LastResult below.\n",(unsigned)r);
                    exitCode=5;
                }
            } else fputs("Cached state; use sudo for a fresh reading.\n",stderr);
            // Never print an old diagnostic sample as this command's result.
            if ((!telemetry && !controlReadback) || !exitCode) printState(service,property);
            if (exitCode || !watch) break;
            if (i+1<iterations) usleep(2000000);
        }
        IOObjectRelease(service);
        return exitCode;
    }
}
