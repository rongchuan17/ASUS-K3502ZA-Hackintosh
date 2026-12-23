#include <CoreVideo/CoreVideo.h>
#include <CoreGraphics/CoreGraphics.h>
#include <IOKit/IOKitLib.h>
#include <mach/mach_time.h>
#include <sys/sysctl.h>
#include <stdio.h>
#include <poll.h>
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
typedef struct {io_registry_entry_t obj;uint64_t id,last,gpu,seen,next;unsigned generation;} Queue;
static Queue slots[256];
static unsigned gen;
static io_service_t root;
static void scan(void){
 io_iterator_t it=0;
 if(IORegistryEntryGetChildIterator(root,kIOServicePlane,&it))return;
 gen++;
 io_registry_entry_t obj;
 while((obj=IOIteratorNext(it))){
  uint64_t id=0;
  if(!IOObjectConformsTo(obj,"IGAccelCommandQueue")||IORegistryEntryGetRegistryEntryID(obj,&id)){IOObjectRelease(obj);continue;}
  Queue *q=NULL;
  for(int i=0;i<256;i++){
   if(slots[i].obj && slots[i].id==id){q=&slots[i];break;}
   if(!slots[i].obj && !q)q=&slots[i];
  }
  if(!q){IOObjectRelease(obj);puts("overflow");continue;}
  if(q->obj){q->generation=gen;IOObjectRelease(obj);continue;}
  CFStringRef owner=IORegistryEntryCreateCFProperty(obj,CFSTR("IOUserClientCreator"),NULL,0);
  char name[160]={};
  if(owner && CFGetTypeID(owner)==CFStringGetTypeID() && CFStringGetCString(owner,name,sizeof name,kCFStringEncodingUTF8)){
   *q=(Queue){.id=id,.obj=obj,.generation=gen};
   printf("N %llu %llu %s\n",clockns(),id,name);
  }else IOObjectRelease(obj);
  if(owner)CFRelease(owner);
 }
 IOObjectRelease(it);
 for(int i=0;i<256;i++)if(slots[i].obj && slots[i].generation!=gen){
  printf("D %llu %llu\n",clockns(),slots[i].id);
  IOObjectRelease(slots[i].obj);slots[i].obj=0;
 }
}
int main(int argc,char**argv){
 if(argc!=2)return 2;
 int dur=atoi(argv[1]);if(dur<1||dur>360)return 3;
 root=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("IntelAccelerator"));
 if(!root)return 4;
 uint64_t start=clockns(),next=start;unsigned samples=0,failed=0;
 int fast=0;struct pollfd cmd={STDIN_FILENO,POLLIN,0};
 while(clockns()-start<dur*1000000000ull){
  if(poll(&cmd,1,0)>0){
   char ch;if(read(0,&ch,1)!=1||ch=='q')break;
   fast=1;next=0;for(int j=0;j<256;j++)slots[j].next=0;
  }
  if(clockns()>=next){scan();next=clockns()+(fast?30000000:90000000);fflush(stdout);}
  for(int i=0;i<256;i++){
   Queue *q=slots+i;if(!q->obj||q->next>clockns())continue;
   CFMutableDictionaryRef d=NULL;uint64_t x=clockns();
   if(IORegistryEntryCreateCFProperties(q->obj,&d,NULL,0)||!d){failed++;continue;}
   long long a=num(d,CFSTR("lastSubmittedTime")),b=num(d,CFSTR("accumulatedGPUTime"));CFRelease(d);
   uint64_t y=clockns();samples++;
   if(a>=0&&b>=0&&(!q->seen||q->last!=a||q->gpu!=b)){
    printf("Q %llu %llu %llu %lld %lld %llu\n",x,y,q->id,a,b,q->seen);
    q->last=a;q->gpu=b;
   }
   q->seen=y;q->next=y+(q->last+150000000ull<y?(fast?16000000ull:200000000ull):0);
  }
  usleep(fast?2000:45000);
 }
 printf("END %llu %u %u\n",clockns(),samples,failed);
 for(int i=0;i<256;i++)if(slots[i].obj)IOObjectRelease(slots[i].obj);
 IOObjectRelease(root);
}
