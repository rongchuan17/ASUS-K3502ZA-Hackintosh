#include <CoreVideo/CoreVideo.h>
#include <CoreGraphics/CoreGraphics.h>
#include <IOKit/IOKitLib.h>
#include <mach/mach_time.h>
#include <sys/sysctl.h>
#include <stdio.h>
#include <time.h>
#include <stdlib.h>
#include <unistd.h>
#include <string.h>
#include <stdatomic.h>
static uint64_t clockns(){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
static uint64_t frames[12000][3];
static atomic_uint nf;
static CVReturn tick(CVDisplayLinkRef d,const CVTimeStamp *n,const CVTimeStamp *o,CVOptionFlags x,CVOptionFlags *y,void *ctx){
 unsigned i=atomic_load(&nf);
 if(i<12000){frames[i][0]=clockns();frames[i][1]=n->hostTime;frames[i][2]=o->hostTime;atomic_store(&nf,i+1);}
 return 0;
}
static long long num(CFDictionaryRef dict,CFStringRef k){
 CFNumberRef n=CFDictionaryGetValue(dict,k);long long z=-1;
 if(n&&CFGetTypeID(n)==CFNumberGetTypeID())CFNumberGetValue(n,kCFNumberLongLongType,&z);
 return z;
}
static io_registry_entry_t q[16];static unsigned nq;
static uint64_t last[16],gpu[16];
static void observe(int i){
 CFMutableDictionaryRef d=NULL;
 if(IORegistryEntryCreateCFProperties(q[i],&d,kCFAllocatorDefault,0)!=0||!d)return;
 long long a=num(d,CFSTR("lastSubmittedTime")),b=num(d,CFSTR("accumulatedGPUTime"));
 CFRelease(d);
 if(a>=0&&b>=0&&(a!=last[i]||b!=gpu[i])){
 printf("Q %llu %d %lld %lld\n",clockns(),i,a,b);last[i]=a;gpu[i]=b;}
}
#include "extra.h"
int main(int argc,char **argv){
 int dur=argc>1?atoi(argv[1]):10;if(dur<1||dur>65)return 3;
 alarm(dur+10);
 root=IORegistryGetRootEntry(kIOMainPortDefault);
 io_iterator_t it=0;
 io_service_t parent=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceNameMatching("IntelAccelerator"));
 if(!parent)parent=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("IntelAccelerator"));
 if(!parent||IORegistryEntryGetChildIterator(parent,kIOServicePlane,&it)!=0)return 4;
 IOObjectRelease(parent);
 io_registry_entry_t e;
 while((e=IOIteratorNext(it))){
  if(!IOObjectConformsTo(e,"IGAccelCommandQueue")){IOObjectRelease(e);continue;}
  CFMutableDictionaryRef d=NULL;int take=0;
  if(IORegistryEntryCreateCFProperties(e,&d,kCFAllocatorDefault,0)==0&&d){
   CFStringRef n=CFDictionaryGetValue(d,CFSTR("IOUserClientCreator"));
   char name[160]={};uint64_t id=0;IORegistryEntryGetRegistryEntryID(e,&id);
   if(n&&CFGetTypeID(n)==CFStringGetTypeID()&&CFStringGetCString(n,name,sizeof name,kCFStringEncodingUTF8)&&nq<16&&
      (strstr(name,", WindowServer")||strstr(name,", Dock")||strstr(name,", Codex")||strstr(name,", ChatGPT"))){
    printf("CLIENT %u %llu %s\n",nq,id,name);take=1;q[nq++]=e;
   } CFRelease(d);
  }
  if(!take)IOObjectRelease(e);
 }
 IOObjectRelease(it);
 mach_timebase_info_data_t tb;mach_timebase_info(&tb);
 CVDisplayLinkRef link=NULL;
 CVReturn rc=CVDisplayLinkCreateWithCGDisplay(CGMainDisplayID(),&link);
 if(!rc){rc=CVDisplayLinkSetOutputCallback(link,tick,NULL);if(!rc)rc=CVDisplayLinkStart(link);}
 printf("START %ld %llu %u %u link=%d queues=%u\n",time(NULL),clockns(),tb.numer,tb.denom,rc,nq);fflush(stdout);
 uint64_t start=clockns(),next=start,mark=start;
 unsigned i=0;
 uint64_t s1=start,s2=start;
 while(clockns()<start+dur*1000000000ull){
   for(unsigned j=0;j<nq;j++)observe(j);
   uint64_t now=clockns();
   if(now>=s1){links();s1=now+20000000;}if(now>=s2){extra(now,0);s2=now+100000000;}
   if(now>=mark){unsigned buf[64];size_t size=sizeof buf;
    int temp=sysctlbyname("debug.xepm.sensors",buf,&size,0,0)==0?buf[3]:0;
    printf("SEC %ld %llu %d %u\n",time(NULL),now,temp,atomic_load(&nf));fflush(stdout);mark+=1000000000ull;}
   next+=2000000; i++;if(next>now)mach_wait_until(mach_absolute_time()+(next-now)*tb.denom/tb.numer);else next=now;
 }
 if(link){CVDisplayLinkStop(link);CVDisplayLinkRelease(link);}
 for(unsigned j=0;j<nq;j++)IOObjectRelease(q[j]);
 for(unsigned j=0;j<atomic_load(&nf);j++)printf("V %llu %llu %llu\n",frames[j][0],frames[j][1],frames[j][2]);
 printf("END %llu %u\n",clockns(),i);
}
