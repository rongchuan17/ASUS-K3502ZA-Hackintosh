#include <unistd.h>
#include <dlfcn.h>
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <mach-o/dyld.h>
#include <sys/stat.h>
#include <assert.h>
#include <time.h>
static int same(const char *a,const char *b){
 struct stat x,y;
 return a&&b&&!stat(a,&x)&&!stat(b,&y)&&x.st_dev==y.st_dev&&x.st_ino==y.st_ino;
}

static uint64_t now(void){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
static id<MTLBuffer> src,dst;
enum{stride=4224,amount=16,span=amount*stride,frames=144};
static int prepare(id<MTLDevice>d){
 const char *expected=getenv("XE_EXPECT");
 unsigned countImages=0;
 for(uint32_t i=0;i<_dyld_image_count();i++){
  const char *p=_dyld_get_image_name(i);
  if(p && [[@(p) lastPathComponent] isEqualToString:@"libxedrv.dylib"]){
   fprintf(stderr,"image %s\n",p);
   if(!same(p,expected))return 21;
   countImages++;
  }
 }
 if(countImages!=1)return 22;
 void *lib=dlopen(expected,RTLD_NOLOAD|RTLD_LAZY);
 assert(lib);
 typedef uint64_t U;
 void (*stats)(U*,U*,U*,U*,U*,U*,U*,U*,U*,U*)=(decltype(stats))dlsym(lib,"xedrv_get_cache_stats");
 assert(stats);U old[10]={},newer[10]={};
 id<MTLCommandQueue>q[2]={[d newCommandQueue],[d newCommandQueue]};
 id<MTLCommandBuffer>first=[q[0] commandBuffer];
 id enc=[first blitCommandEncoder];
 Dl_info info={};
 IMP imp=[enc methodForSelector:@selector(copyFromBuffer:sourceOffset:toBuffer:destinationOffset:size:)];
 if(!dladdr((void*)stats,&info)||!same(info.dli_fname,expected))return 23;
 if(!dladdr((void*)imp,&info))return 24;
 fprintf(stderr,"copy %s\n",info.dli_fname);
 if(!same(info.dli_fname,expected))return 25;
 IMP fill=[enc methodForSelector:@selector(fillBuffer:range:value:)];
 assert(dladdr((void*)fill,&info)&&same(info.dli_fname,expected));
 [enc endEncoding];[first commit];[first waitUntilCompleted];assert(first.status==4);

 src=[d newBufferWithLength:span options:MTLResourceStorageModeShared];
 dst=[d newBufferWithLength:span*frames options:MTLResourceStorageModeShared];
 assert(src&&dst);
 for(int i=0;i<span;i++)((unsigned char*)src.contents)[i]=(i*17)^(i>>10);
 memset(dst.contents,165,span*frames);return 0;
}
static void workload(id<MTLCommandBuffer>b,int k){
 if(k<0||k>=frames)return;
 id<MTLBlitCommandEncoder>e=[b blitCommandEncoder];assert(e);
 for(int j=0;j<amount;j++){
  int off=j*stride+((k+j)%16)*4,to=span*k+off+64;
  [e copyFromBuffer:src sourceOffset:off toBuffer:dst destinationOffset:to size:4096];
  [e fillBuffer:dst range:NSMakeRange(to+2048,2048) value:1+(k*37+j*11)%255];
 }
 [e endEncoding];
}
static void verify(){
 unsigned char ref[span];
 for(int k=0;k<frames;k++){
  memset(ref,165,span);
  for(int j=0;j<amount;j++){
   int off=j*stride+((k+j)%16)*4;
   memcpy(ref+off+64,(char*)src.contents+off,2048);
   memset(ref+off+64+2048,1+(k*37+j*11)%255,2048);
  }
  assert(!memcmp(ref,(char*)dst.contents+k*span,span));
 }
}
#import <Cocoa/Cocoa.h>
#import <QuartzCore/QuartzCore.h>
#import <Metal/Metal.h>
#import <CoreVideo/CoreVideo.h>
#include <atomic>
struct Row {double tick,start,commit,available,returned,target;std::atomic<double> notified,complete;std::atomic<double> gs,ge,shown;std::atomic<int> status;};
static Row rows[1600];
static std::atomic<bool> pending;
static std::atomic<int> commits;
static std::atomic<int> ticks;
static dispatch_group_t jobs;static double entered[1600];static int n;static char mode;static double cv[1600];
static CAMetalLayer *layer;
static id<MTLCommandQueue> queue;
static std::atomic<bool> running;
static dispatch_queue_t renderer;

static dispatch_queue_t worker,display;
static bool busy;
static double deferred;
static void schedule(double t);
static const char *order;
static double beginWork[1600],endWork[1600],getTime[1600];
static void draw(double t,double start){
 int i=n,k=i-24;
 char method=k>=0 && k<frames ? order[k/48] : 'S';
 __block id<MTLCommandBuffer> b=nil;
 auto encode=^{
   @autoreleasepool{
    beginWork[i]=CACurrentMediaTime();
    b=[queue commandBuffer];assert(b);
    workload(b,k);
    endWork[i]=CACurrentMediaTime();
   }
 };

 __block id<CAMetalDrawable> d=nil;
 __block double got=0;
 auto acquire=^{
  @autoreleasepool{
   getTime[i]=CACurrentMediaTime();
   d=[layer nextDrawable];assert(d);
   got=CACurrentMediaTime();
  }
 };
 auto finish=^{
 @autoreleasepool{
 assert(b);
 Row *r=&rows[i];r->available=got;r->tick=t;r->start=start;
 auto p=[MTLRenderPassDescriptor renderPassDescriptor];
 auto a=p.colorAttachments[0];a.texture=d.texture;a.loadAction=MTLLoadActionClear;a.storeAction=MTLStoreActionStore;
 a.clearColor=MTLClearColorMake(.06,.19+.055*sin(t*3),.33,1);
 [[b renderCommandEncoderWithDescriptor:p] endEncoding];
 [d addPresentedHandler:^(id<MTLDrawable> x){r->notified=CACurrentMediaTime();r->shown=x.presentedTime>0?x.presentedTime:-1;}];
 [b addCompletedHandler:^(id<MTLCommandBuffer>x){r->complete=CACurrentMediaTime();r->gs=x.GPUStartTime;r->ge=x.GPUEndTime;r->status=(int)x.status;}];
 [b presentDrawable:d];r->commit=CACurrentMediaTime();[b commit];r->returned=CACurrentMediaTime();

 }
 };
 auto done=^{
  assert(i==n);++n;busy=false;
  double next=deferred;deferred=0;
  dispatch_group_leave(jobs);
  if(next && running && n<180)schedule(next);
 };
 dispatch_group_enter(jobs);
 if(method=='S'){
  acquire();encode();finish();done();
 }else{
  auto group=dispatch_group_create();
  if(method=='A'){
   dispatch_group_async(group,worker,encode);
   dispatch_group_async(group,display,acquire);
  }else{
   assert(method=='D');
   dispatch_group_async(group,display,^{acquire();encode();});
  }
  dispatch_group_notify(group,display,^{
   finish();
   dispatch_async(dispatch_get_main_queue(),done);
  });
 }
}
static void schedule(double t){
 if(busy){if(!deferred)deferred=t;return;}
 busy=true;draw(t,CACurrentMediaTime());
}
static CVReturn step(CVDisplayLinkRef,const CVTimeStamp*,const CVTimeStamp*,CVOptionFlags,CVOptionFlags*,void*){
 int index=ticks++;if(index<1600){
 cv[index]=CACurrentMediaTime();
 dispatch_group_async(jobs,dispatch_get_main_queue(),^{ entered[index]=CACurrentMediaTime(); });
}if(mode!='C'&&mode!='W')return 0;
 if(pending.exchange(true))return 0;
 double t=CACurrentMediaTime();
 dispatch_group_async(jobs,renderer,^{
 @autoreleasepool {
 pending=false;

 if(running&&n<180)schedule(t);
 }
 });
 return 0;
}
static void spin(double s){
 NSDate *end=[NSDate dateWithTimeIntervalSinceNow:s];
 while(end.timeIntervalSinceNow>0)@autoreleasepool{
 NSEvent *e=[NSApp nextEventMatchingMask:NSEventMaskAny untilDate:end inMode:NSDefaultRunLoopMode dequeue:YES];
 if(e)[NSApp sendEvent:e];
 }
}
int main(int argc,char**argv){@autoreleasepool{
 [NSApplication sharedApplication];[NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];[NSApp finishLaunching];
 NSRect f=NSScreen.mainScreen.visibleFrame;
 NSPanel *w=[[NSPanel alloc]initWithContentRect:NSMakeRect(NSMaxX(f)-204,NSMinY(f)+12,192,48) styleMask:NSWindowStyleMaskBorderless|NSWindowStyleMaskNonactivatingPanel backing:NSBackingStoreBuffered defer:NO];
 w.releasedWhenClosed=NO;w.ignoresMouseEvents=YES;w.level=NSFloatingWindowLevel;w.hidesOnDeactivate=NO;
 layer=[CAMetalLayer layer];layer.device=MTLCreateSystemDefaultDevice();queue=[layer.device newCommandQueue];if(!queue)return 2; if(prepare(layer.device))return 51;
 layer.pixelFormat=MTLPixelFormatBGRA8Unorm;layer.displaySyncEnabled=YES;layer.maximumDrawableCount=3;
 w.contentView.wantsLayer=YES;w.contentView.layer=layer;layer.frame=w.contentView.bounds;layer.drawableSize=[w convertRectToBacking:w.contentView.bounds].size;
 [w orderFrontRegardless];[CATransaction flush];
 if(argc!=2)return 10;
 jobs=dispatch_group_create();
 mode=toupper(argv[1][0]);

 renderer=dispatch_get_main_queue();
 order=getenv("ORDER");assert(order&&strlen(order)==3);
 worker=dispatch_queue_create("foreground.encode",dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL,QOS_CLASS_USER_INTERACTIVE,0));
 display=dispatch_queue_create("foreground.present",dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL,QOS_CLASS_USER_INTERACTIVE,0));
 CVDisplayLinkRef link;
 if(CVDisplayLinkCreateWithCGDisplay(CGMainDisplayID(),&link)||CVDisplayLinkSetOutputCallback(link,step,NULL)||CVDisplayLinkStart(link))return 3;
 running=true;double limit=CACurrentMediaTime()+4; while(n<180&&CACurrentMediaTime()<limit)spin(.004);running=false;CVDisplayLinkStop(link);
 double until=CACurrentMediaTime()+1;
 while(dispatch_group_wait(jobs,DISPATCH_TIME_NOW)){
  if(CACurrentMediaTime()>until)return 13;
  spin(.005);
 }
 spin(.25);if(commits.load())return 12;
 [w orderOut:nil];[w close];CVDisplayLinkRelease(link);
 fprintf(stderr,"ticks=%d frames=%d\n",ticks.load(),n);
 for(int j=0;j<ticks&&j<1600;j++)fprintf(stderr,"T %.9f %.9f\n",cv[j],entered[j]);
 for(int i=0;i<n;i++){Row&r=rows[i];printf("%.9f %.9f %.9f %.9f %.9f %.9f %d %.9f %.9f %.9f %.9f %.9f %.9f %.9f %.9f\n",r.tick,r.start,r.commit,r.gs.load(),r.ge.load(),r.shown.load(),r.status.load(),r.available,r.returned,r.target,r.complete.load(),r.notified.load(),beginWork[i],endWork[i],getTime[i]);}
 if(n<180)return 53;verify();return 0;
}}
