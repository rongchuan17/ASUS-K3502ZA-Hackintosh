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
static void draw(id<CAMetalDrawable> d,double t,double start,double target){
 if(d){
 Row *r=&rows[n++];r->available=target>0?target:CACurrentMediaTime();r->target=target;r->tick=t;r->start=start;
 auto p=[MTLRenderPassDescriptor renderPassDescriptor];
 auto a=p.colorAttachments[0];a.texture=d.texture;a.loadAction=MTLLoadActionClear;a.storeAction=MTLStoreActionStore;
 a.clearColor=MTLClearColorMake(.06,.19+.055*sin(t*3),.33,1);
 id<MTLCommandBuffer> b=[queue commandBuffer];
 [[b renderCommandEncoderWithDescriptor:p] endEncoding];
 [d addPresentedHandler:^(id<MTLDrawable> x){r->notified=CACurrentMediaTime();r->shown=x.presentedTime>0?x.presentedTime:-1;}];
 [b addCompletedHandler:^(id<MTLCommandBuffer>x){r->complete=CACurrentMediaTime();r->gs=x.GPUStartTime;r->ge=x.GPUEndTime;r->status=(int)x.status;}];
 [b presentDrawable:d];r->commit=CACurrentMediaTime();[b commit];r->returned=CACurrentMediaTime();
 if(n==40) {fprintf(stderr,"ready\n");fflush(stderr);}
 }
}
@interface Driver:NSObject<CAMetalDisplayLinkDelegate>
@end
@implementation Driver
- (void)metalDisplayLink:(CAMetalDisplayLink*)link needsUpdate:(CAMetalDisplayLinkUpdate*)u{
 @autoreleasepool{
 if(!running||n>=1600)return;
 double t=CACurrentMediaTime();
 draw(u.drawable,t,t,0);
 }
}
@end
static CVReturn step(CVDisplayLinkRef,const CVTimeStamp*,const CVTimeStamp*,CVOptionFlags,CVOptionFlags*,void*){
 int index=ticks++;if(index<1600){
 cv[index]=CACurrentMediaTime();
 dispatch_group_async(jobs,dispatch_get_main_queue(),^{ entered[index]=CACurrentMediaTime(); });
}if(mode!='C'&&mode!='W'&&mode!='D')return 0;
 if(pending.exchange(true))return 0;
 double t=CACurrentMediaTime();
 dispatch_group_async(jobs,renderer,^{
 @autoreleasepool {
 pending=false;
 if(running&&(mode=='W'||n<1600)){
 double start=CACurrentMediaTime();
 id<CAMetalDrawable> d=[layer nextDrawable];
 if(mode=='W'){
  double acquired=CACurrentMediaTime();
  commits++;
  dispatch_group_async(jobs,dispatch_get_main_queue(),^{
   @autoreleasepool{if(n<1600)draw(d,t,start,acquired);}
   commits--;
  });
 }else draw(d,t,start,0);
 }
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
 layer=[CAMetalLayer layer];layer.device=MTLCreateSystemDefaultDevice();queue=[layer.device newCommandQueue];if(!queue)return 2;
 layer.pixelFormat=MTLPixelFormatBGRA8Unorm;layer.displaySyncEnabled=YES;layer.maximumDrawableCount=3;
 w.contentView.wantsLayer=YES;w.contentView.layer=layer;layer.frame=w.contentView.bounds;layer.drawableSize=[w convertRectToBacking:w.contentView.bounds].size;
 [w orderFrontRegardless];[CATransaction flush];
 if(argc!=2)return 10;
 jobs=dispatch_group_create();
 mode=toupper(argv[1][0]);
 renderer=(mode=='W'||mode=='D')?dispatch_queue_create("panel.render",dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL,QOS_CLASS_USER_INTERACTIVE,0)):dispatch_get_main_queue();
 Driver * __attribute__((objc_precise_lifetime)) driver=[Driver new];
 CAMetalDisplayLink *metal=nil;
 if(mode=='M'){
  metal=[[CAMetalDisplayLink alloc]initWithMetalLayer:layer];
  metal.delegate=driver;metal.preferredFrameRateRange=CAFrameRateRangeMake(120,120,120);
  [metal addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
 }
 CVDisplayLinkRef link;
 if(CVDisplayLinkCreateWithCGDisplay(CGMainDisplayID(),&link)||CVDisplayLinkSetOutputCallback(link,step,NULL)||CVDisplayLinkStart(link))return 3;
 running=true;spin(3.8);running=false;[metal invalidate];CVDisplayLinkStop(link);
 double until=CACurrentMediaTime()+1;
 while(dispatch_group_wait(jobs,DISPATCH_TIME_NOW)){
  if(CACurrentMediaTime()>until)return 13;
  spin(.005);
 }
 spin(.25);if(commits.load())return 12;
 [w orderOut:nil];[w close];CVDisplayLinkRelease(link);
 fprintf(stderr,"ticks=%d frames=%d\n",ticks.load(),n);
 for(int j=0;j<ticks&&j<1600;j++)fprintf(stderr,"T %.9f %.9f\n",cv[j],entered[j]);
 for(int i=0;i<n;i++){Row&r=rows[i];printf("%.9f %.9f %.9f %.9f %.9f %.9f %d %.9f %.9f %.9f %.9f %.9f\n",r.tick,r.start,r.commit,r.gs.load(),r.ge.load(),r.shown.load(),r.status.load(),r.available,r.returned,r.target,r.complete.load(),r.notified.load());}
 return n<50;
}}
