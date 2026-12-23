#import <Cocoa/Cocoa.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#import <CoreVideo/CoreVideo.h>
#include <atomic>
#include <cmath>
#include <vector>
#include <dlfcn.h>
static double now(){return CACurrentMediaTime();}
struct Frame{
 double tick,start,acquired,commit,returned;
 std::atomic<double> gs{},ge{},complete{},shown{},notified{};
 std::atomic<int> state{};
 int cursor;
};
static Frame rows[1200];
static int count,limit,failed;
static std::atomic<int> ticks{},skipped{},done{},seen{};
static std::atomic<bool> busy{},active{};
static CAMetalLayer *panel;
static id<MTLCommandQueue> queue;
static id<MTLTexture> doc;
static id<MTLRenderPipelineState> pipeState;
static double hz;
static bool scroll;
static int width=336,height=192;
static NSString* shader=@R"(
#include <metal_stdlib>
using namespace metal;
vertex float4 origin(uint id [[vertex_id]]){
 return float4(id==1?3.f:-1.f,id==2?3.f:-1.f,0,1);
}
fragment half4 show(float4 pos [[position]],texture2d<half,access::read> img [[texture(0)]],constant uint4 &p [[buffer(0)]]){
 uint2 xy=uint2(pos.xy);
 if(xy.y<4)return xy.x<p.y?half4(.29,.81,.71,1):half4(.14,.24,.31,1);
 xy.y+=p.x;
 return img.read(xy);
}
)";
static bool prepare(id<MTLDevice> dev){
 queue=[dev newCommandQueue];
 NSError *err=nil;
 auto lib=[dev newLibraryWithSource:shader options:nil error:&err];
 if(!lib){NSLog(@"%@",err);return false;}
 auto d=[MTLRenderPipelineDescriptor new];
 d.vertexFunction=[lib newFunctionWithName:@"origin"];d.fragmentFunction=[lib newFunctionWithName:@"show"];
 d.colorAttachments[0].pixelFormat=MTLPixelFormatBGRA8Unorm;
 pipeState=[dev newRenderPipelineStateWithDescriptor:d error:&err];
 if(!pipeState||!queue){NSLog(@"%@",err);return false;}
 // Rasterize only our own local text once. No screen, clipboard, network or user files.
 const int H=height*6;
 std::vector<unsigned> buf(width*H);
 auto space=CGColorSpaceCreateDeviceRGB();
 auto ctx=CGBitmapContextCreate(buf.data(),width,H,8,4*width,space,kCGBitmapByteOrder32Little|kCGImageAlphaPremultipliedFirst);
 CGColorSpaceRelease(space);if(!ctx)return false;
 [NSGraphicsContext saveGraphicsState];
 NSGraphicsContext.currentContext=[NSGraphicsContext graphicsContextWithCGContext:ctx flipped:NO];
 auto items=@[@"渲染与显示",@"计算与复制",@"窗口合成",@"队列与等待",@"帧间隔",@"负载与温度"];
 int stride=height/3;
 for(int i=0;i<18;i++){
  int y=H-(i+1)*stride;
  CGContextSetRGBFillColor(ctx,.063+.013*(i%2),.111+.013*(i%2),.16+.015*(i%2),1);
  CGContextFillRect(ctx,CGRectMake(0,y,width,stride));
  NSString *title=[NSString stringWithFormat:@"%02d    %@",i+1,items[i%6]];
  [title drawAtPoint:NSMakePoint(width*.055,y+stride*.46) withAttributes:@{NSFontAttributeName:[NSFont systemFontOfSize:stride*.235 weight:NSFontWeightMedium],NSForegroundColorAttributeName:NSColor.whiteColor}];
  [@"K3502ZA     /     v25     ·     本地呈现检查" drawAtPoint:NSMakePoint(width*.055,y+stride*.15) withAttributes:@{NSFontAttributeName:[NSFont systemFontOfSize:stride*.17],NSForegroundColorAttributeName:[NSColor colorWithWhite:.77 alpha:1]}];
 }
 [NSGraphicsContext restoreGraphicsState];CGContextRelease(ctx);
 auto td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:width height:H mipmapped:NO];
 td.storageMode=MTLStorageModeShared;td.usage=MTLTextureUsageShaderRead;
 doc=[dev newTextureWithDescriptor:td];if(!doc)return false;
 [doc replaceRegion:MTLRegionMake2D(0,0,width,H) mipmapLevel:0 withBytes:buf.data() bytesPerRow:width*4];
 return true;
}
static void render(double tick){
 double start=now();
 auto drawable=[panel nextDrawable];
 if(!drawable){failed=1;return;}
 Frame *r=&rows[count];r->tick=tick;r->start=start;r->acquired=now();
 r->cursor=scroll?(int)((1-cos(2*M_PI*count/limit))*height*2):0;
 unsigned arg[4]={(unsigned)r->cursor,(unsigned)(width*(count+1)/limit),0,0};
 auto pass=[MTLRenderPassDescriptor renderPassDescriptor];auto a=pass.colorAttachments[0];
 a.texture=drawable.texture;a.loadAction=MTLLoadActionDontCare;a.storeAction=MTLStoreActionStore;
 auto cb=[queue commandBuffer];auto enc=[cb renderCommandEncoderWithDescriptor:pass];
 if(!enc){failed=2;return;}
 [enc setRenderPipelineState:pipeState];[enc setFragmentTexture:doc atIndex:0];[enc setFragmentBytes:arg length:sizeof(arg) atIndex:0];
 [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[enc endEncoding];
 [drawable addPresentedHandler:^(id<MTLDrawable> x){r->shown=x.presentedTime;r->notified=now();++seen;}];
 [cb addCompletedHandler:^(id<MTLCommandBuffer> x){r->gs=x.GPUStartTime;r->ge=x.GPUEndTime;r->complete=now();r->state=(int)x.status;++done;}];
 [cb presentDrawable:drawable];r->commit=now();[cb commit];r->returned=now();count++;
}
static CVReturn step(CVDisplayLinkRef,const CVTimeStamp*,const CVTimeStamp*,CVOptionFlags,CVOptionFlags*,void*){
 if(!active)return 0;
 ++ticks;
 if(busy.exchange(true)){++skipped;return 0;}
 double t=now();
 dispatch_async(dispatch_get_main_queue(),^{
  @autoreleasepool{if(active&&count<limit&&!failed)render(t);}
  busy=false;
 });
 return 0;
}
static void spin(){
 @autoreleasepool{
  auto e=[NSApp nextEventMatchingMask:NSEventMaskAny untilDate:[NSDate dateWithTimeIntervalSinceNow:.002] inMode:NSDefaultRunLoopMode dequeue:YES];
  if(e)[NSApp sendEvent:e];
 }
}
static void mode(CGDirectDisplayID display,const char* key){
 auto m=CGDisplayCopyDisplayMode(display);
 if(!m)return;
 fprintf(stderr,"%s %u %zu %zu %zu %zu %.5f\n",key,display,CGDisplayModeGetWidth(m),CGDisplayModeGetHeight(m),CGDisplayModeGetPixelWidth(m),CGDisplayModeGetPixelHeight(m),CGDisplayModeGetRefreshRate(m));
 CGDisplayModeRelease(m);
}
#include "ui.inc"
int main(int argc,char**argv){@autoreleasepool{
 if(argc!=2||(strcmp(argv[1],"still")&&strcmp(argv[1],"scroll")))return 2;
 scroll=!strcmp(argv[1],"scroll");
 [NSApplication sharedApplication];[NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];[NSApp finishLaunching];
 NSScreen *screen=NSScreen.screens.firstObject;
 CGDirectDisplayID display=[screen.deviceDescription[@"NSScreenNumber"] unsignedIntValue];
 if(!screen||!CGDisplayIsActive(display)||CGDisplayIsAsleep(display))return 3;
 mode(display,"begin");
 CVDisplayLinkRef link;
 if(CVDisplayLinkCreateWithCGDisplay(display,&link))return 4;
 CVTime period=CVDisplayLinkGetNominalOutputVideoRefreshPeriod(link);
 if(period.timeValue<=0)return 5;
 hz=(double)period.timeScale/period.timeValue;
 if(hz<49||hz>145)return 6;
 limit=round(hz*4);
 NSRect f=screen.visibleFrame;
 NSPanel *w=[[NSPanel alloc]initWithContentRect:NSMakeRect(NSMaxX(f)-760,NSMinY(f)+16,744,192) styleMask:NSWindowStyleMaskBorderless|NSWindowStyleMaskNonactivatingPanel backing:NSBackingStoreBuffered defer:NO];
 w.releasedWhenClosed=NO;w.ignoresMouseEvents=YES;w.level=NSFloatingWindowLevel;w.hidesOnDeactivate=NO;w.hasShadow=NO;
 panel=[CAMetalLayer layer];panel.device=MTLCreateSystemDefaultDevice();
 panel.pixelFormat=MTLPixelFormatBGRA8Unorm;panel.displaySyncEnabled=YES;panel.maximumDrawableCount=3;
 NSView *probe=[[NSView alloc]initWithFrame:NSMakeRect(0,0,336,192)];
 w.contentView.wantsLayer=YES;[w.contentView addSubview:probe];
 probe.wantsLayer=YES;probe.layer=panel;panel.frame=probe.bounds;panel.drawableSize=[w convertRectToBacking:probe.bounds].size;
 buildColumns(w.contentView);
 width=panel.drawableSize.width;height=panel.drawableSize.height;
 if(!prepare(panel.device))return 7;
 if(!dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",RTLD_LAZY|RTLD_NOLOAD)||!dlopen("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib",RTLD_LAZY|RTLD_NOLOAD))return 8;
 fprintf(stderr,"profile %s %.7f %d %d %d\n",argv[1],hz,width,height,limit);
 if(CVDisplayLinkSetOutputCallback(link,step,NULL)||CVDisplayLinkStart(link))return 9;
 [w orderFrontRegardless];[CATransaction flush];
 startColumns();active=true;double until=now()+7;
 while(count<limit&&!failed&&now()<until)spin();
 active=false;[timer invalidate];fprintf(stderr,"updates %u\n",updates);CVDisplayLinkStop(link);
 until=now()+1;
 while((seen<count||done<count||busy)&&now()<until)spin();
 mode(display,"end");
 fprintf(stderr,"result %d %d %d %d %d %d %d\n",count,ticks.load(),skipped.load(),done.load(),seen.load(),failed,!!(w.occlusionState&NSWindowOcclusionStateVisible));
 [w orderOut:nil];[w close];CVDisplayLinkRelease(link);
 for(int i=0;i<count;i++){
  Frame&r=rows[i];
  printf("%d %d %.9f %.9f %.9f %.9f %.9f %.9f %.9f %.9f %.9f %.9f %d\n",i,r.cursor,r.tick,r.start,r.acquired,r.commit,r.returned,r.gs.load(),r.ge.load(),r.complete.load(),r.shown.load(),r.notified.load(),r.state.load());
 }
 return failed||count!=limit||done!=count||seen!=count?10:0;
}}
