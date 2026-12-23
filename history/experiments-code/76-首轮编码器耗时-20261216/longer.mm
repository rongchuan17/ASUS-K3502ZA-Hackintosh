#import <Cocoa/Cocoa.h>
#import <QuartzCore/QuartzCore.h>
#import <Metal/Metal.h>
#import <CoreVideo/CoreVideo.h>
#include <atomic>
struct Row {double tick,start,commit;std::atomic<double> gs,ge,shown;std::atomic<int> status;};
static Row rows[1600];
static std::atomic<bool> pending;
static std::atomic<int> ticks;
static int n;
static CAMetalLayer *layer;
static id<MTLCommandQueue> queue;
static bool running;
static CVReturn step(CVDisplayLinkRef,const CVTimeStamp*,const CVTimeStamp*,CVOptionFlags,CVOptionFlags*,void*){
 ticks++;
 if(pending.exchange(true))return 0;
 double t=CACurrentMediaTime();
 dispatch_async(dispatch_get_main_queue(),^{
 @autoreleasepool {
 pending=false;
 if(running&&n<1600){
 double start=CACurrentMediaTime();
 id<CAMetalDrawable> d=[layer nextDrawable];
 if(d){
 Row *r=&rows[n++];r->tick=t;r->start=start;
 auto p=[MTLRenderPassDescriptor renderPassDescriptor];
 auto a=p.colorAttachments[0];a.texture=d.texture;a.loadAction=MTLLoadActionClear;a.storeAction=MTLStoreActionStore;
 a.clearColor=MTLClearColorMake(.06,.19+.055*sin(t*3),.33,1);
 id<MTLCommandBuffer> b=[queue commandBuffer];
 [[b renderCommandEncoderWithDescriptor:p] endEncoding];
 [d addPresentedHandler:^(id<MTLDrawable> x){r->shown=x.presentedTime>0?x.presentedTime:-1;}];
 [b addCompletedHandler:^(id<MTLCommandBuffer>x){r->gs=x.GPUStartTime;r->ge=x.GPUEndTime;r->status=(int)x.status;}];
 [b presentDrawable:d];r->commit=CACurrentMediaTime();[b commit];
 if(n==40) {fprintf(stderr,"ready\n");fflush(stderr);}
 }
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
 CVDisplayLinkRef link;
 if(CVDisplayLinkCreateWithCGDisplay(CGMainDisplayID(),&link)||CVDisplayLinkSetOutputCallback(link,step,NULL)||CVDisplayLinkStart(link))return 3;
 running=true;spin(argc>1?4.6:1.6);running=false;CVDisplayLinkStop(link);spin(.25);
 [w orderOut:nil];[w close];CVDisplayLinkRelease(link);
 fprintf(stderr,"ticks=%d frames=%d\n",ticks.load(),n);
 for(int i=0;i<n;i++){Row&r=rows[i];printf("%.9f %.9f %.9f %.9f %.9f %.9f %d\n",r.tick,r.start,r.commit,r.gs.load(),r.ge.load(),r.shown.load(),r.status.load());}
 return n<50;
}}
