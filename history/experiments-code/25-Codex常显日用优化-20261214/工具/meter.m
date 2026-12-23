// Read-only. Sample IOKit + RAPL without repeatedly spawning utilities.
// Window metadata is restricted to visibility and size. Never read window titles or pixels.
#import <Foundation/Foundation.h>
#import <IOKit/IOKitLib.h>
#import <CoreGraphics/CoreGraphics.h>
#include <sys/sysctl.h>
#include <time.h>
#include <unistd.h>
#include <mach/mach.h>
struct Energy {uint32_t version,ncpu,tj,temp; uint8_t cores[32],types[32]; uint32_t unit,pad; uint64_t pkg,ia,gt;};
static NSNumber *number(io_registry_entry_t service,NSString *key) {
 id v=CFBridgingRelease(IORegistryEntryCreateCFProperty(service,(__bridge CFStringRef)key,kCFAllocatorDefault,0));
 if([v isKindOfClass:[NSNumber class]])return v;
 if([v isKindOfClass:[NSData class]] && [v length]==8){uint64_t n;[v getBytes:&n length:8];return @(n);}
 return nil;
}
static double mono(void){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW)/1e9;}
static NSDictionary *geometry(void){
 NSArray *windows=CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly|kCGWindowListExcludeDesktopElements,kCGNullWindowID));
 double area=0;NSDictionary *best=@{};
 for(NSDictionary *w in windows){
  NSString *name=w[(id)kCGWindowOwnerName];
  if(![name isEqual:@"ChatGPT"]&&![name isEqual:@"Codex"])continue;
  NSDictionary *b=w[(id)kCGWindowBounds];
  double a=[b[@"Width"] doubleValue]*[b[@"Height"] doubleValue];
  if(a>area){area=a;best=@{@"width":b[@"Width"],@"height":b[@"Height"],@"name":name};}
 }
 return best;
}
int main(int argc,char **argv){ @autoreleasepool{
 int n=argc==2?atoi(argv[1]):0;
 if(n<1||n>600)return 2;
 io_service_t gpu=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceNameMatching("IntelAccelerator"));
 io_service_t hid=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("IOHIDSystem"));
 if(!gpu||!hid){fprintf(stderr,"service gpu=%u hid=%u\n",gpu,hid);return 3;}
 double start=mono();mach_port_t host=mach_host_self();
 for(int i=0;i<=n;i++) @autoreleasepool{
  double d=start+i-mono();if(d>0) usleep((useconds_t)(1e6*d));
  NSMutableDictionary *o=[NSMutableDictionary dictionary];
  struct Energy en={0};size_t len=sizeof(en);
  if(sysctlbyname("debug.xepm.sensors",&en,&len,NULL,0)||len!=sizeof(en)||en.version!=1||en.unit>31||!en.unit)return 4;
  o[@"t"]=@(mono());o[@"wall"]=@([[NSDate date]timeIntervalSince1970]);o[@"temp"]=@(en.temp);o[@"tj"]=@(en.tj);o[@"unit"]=@(en.unit);o[@"pkg"]=@(en.pkg);o[@"ia"]=@(en.ia);o[@"gt"]=@(en.gt);
  NSNumber *idle=number(hid,@"HIDIdleTime");if(idle)o[@"idle"]=@(idle.doubleValue/1e9);
  if(i%5==0||i==n)o[@"window"]=geometry();
  host_cpu_load_info_data_t cpu={0};mach_msg_type_number_t size=HOST_CPU_LOAD_INFO_COUNT;
  if(host_statistics(host,HOST_CPU_LOAD_INFO,(host_info_t)&cpu,&size)==KERN_SUCCESS)o[@"cpu"]=@[@(cpu.cpu_ticks[0]),@(cpu.cpu_ticks[1]),@(cpu.cpu_ticks[2]),@(cpu.cpu_ticks[3])];
  for(NSString *k in @[@"perf-rb-submits-rcs",@"perf-rb-submits-bcs",@"perf-rb-submits-ccs",@"fw-hold-render-ms",@"fw-hold-blitter-ms",@"rcs-single-el-blocks",@"rec-resets",@"rec-801-seen",@"wake-timeout-count",@"gpu-reset-diag-count"]){
   NSNumber *v=number(gpu,[@"xe-" stringByAppendingString:k]);if(!v){fprintf(stderr,"unavailable %s\n",k.UTF8String);return 5;}o[k]=v;
  }
  for(NSString *k in @[@"wait_pri_wins",@"async_hw_waits",@"async_defers",@"rcs_el1_seen",@"bcs_idlw",@"ccs_idlw",@"high_pri_credits",@"pri_boost"]){
   unsigned value=0;size_t l=sizeof(value);
   if(!sysctlbyname([@"debug.xepm." stringByAppendingString:k].UTF8String,&value,&l,NULL,0))o[k]=@(value);
  }
  io_iterator_t it=0;
  if(IORegistryEntryGetChildIterator(gpu,kIOServicePlane,&it)==KERN_SUCCESS){
   io_registry_entry_t u;NSMutableDictionary *clients=[NSMutableDictionary dictionary];
   while((u=IOIteratorNext(it))){
    NSNumber *sub=number(u,@"lastSubmittedTime");
    if(sub){
     NSString *who=CFBridgingRelease(IORegistryEntryCreateCFProperty(u,CFSTR("IOUserClientCreator"),kCFAllocatorDefault,0));
     NSString *kind=@"other";
     for(NSString *s in @[@"Codex",@"ChatGPT",@"WindowServer",@"cadence_probe",@"bg_load_worker"])if(who&&[who containsString:s]){kind=s;break;}
     uint64_t idn=0;if(IORegistryEntryGetRegistryEntryID(u,&idn)==KERN_SUCCESS) clients[@(idn).stringValue]=@[kind,sub,number(u,@"accumulatedGPUTime")?:@0];
    }IOObjectRelease(u);
   }
   IOObjectRelease(it);o[@"clients"]=clients;
  }
  o[@"self_cpu_ms"]=@(clock()*1000./CLOCKS_PER_SEC);
  NSData *json=[NSJSONSerialization dataWithJSONObject:o options:0 error:nil];if(!json)return 6;
  fwrite(json.bytes,1,json.length,stdout);putchar('\n');fflush(stdout);
 }
 IOObjectRelease(gpu);IOObjectRelease(hid);return 0;
}}
