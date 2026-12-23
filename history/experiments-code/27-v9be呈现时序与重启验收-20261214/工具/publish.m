// Passive readback only. Record registry publication times, not individual GPU jobs.
#import <Foundation/Foundation.h>
#import <IOKit/IOKitLib.h>
#include <time.h>
#include <unistd.h>
static double now(void){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW)*1e-9;}
static unsigned value(io_service_t g, CFStringRef key){
 id obj=CFBridgingRelease(IORegistryEntryCreateCFProperty(g,key,kCFAllocatorDefault,0));
 if(![obj isKindOfClass:NSNumber.class]){fprintf(stderr,"missing property\n");exit(2);}
 return [obj unsignedIntValue];
}
int main(void){@autoreleasepool{
 io_service_t g=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceNameMatching("IntelAccelerator"));
 if(!g)return 3;
 puts("t,tick,rcs,bcs,active,cpu_ms");
 double start=now();unsigned prev=0;
 for(int i=0;i<=1500;i++)@autoreleasepool{
  double delay=start+.02*i-now();if(delay>0)usleep((useconds_t)(delay*1e6));
  unsigned t=value(g,CFSTR("xe-perf-total-ticks"));
  if(t==prev)continue;
  double when=now();unsigned r=value(g,CFSTR("xe-perf-rb-submits-rcs"));
  unsigned b=value(g,CFSTR("xe-perf-rb-submits-bcs"));
  unsigned a=value(g,CFSTR("xe-perf-active-ticks"));
  if(t!=value(g,CFSTR("xe-perf-total-ticks")))continue;
  printf("%.6f,%u,%u,%u,%u,%.3f\n",when,t,r,b,a,clock()*1000./CLOCKS_PER_SEC);
  fflush(stdout);prev=t;
 }
 IOObjectRelease(g);return 0;
}}
