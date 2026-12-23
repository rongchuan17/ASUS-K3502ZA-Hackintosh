#import <AppKit/AppKit.h>
#import <CoreVideo/CoreVideo.h>
#import <Metal/Metal.h>
#import <QuartzCore/CAMetalLayer.h>
#import <CoreImage/CoreImage.h>
#import <stdatomic.h>
#import <unistd.h>
#include <math.h>
typedef struct { double tick, target, start, drawable, submit, gpu0,gpu1,completed,shown,callback; int st,phase,seq,scheduled; } Row;
static Row records[12000];
static atomic_int nTicks,done,shown,phase,alive,ciFrames,ciErr;
static dispatch_source_t source;
static CVReturn tick(CVDisplayLinkRef dl,const CVTimeStamp*now,const CVTimeStamp*next,CVOptionFlags fi,CVOptionFlags*fo,void*ctx){
 int i=atomic_load(&nTicks);if(i>=12000)return kCVReturnError;
 records[i].tick=CACurrentMediaTime();records[i].target=next->hostTime/CVGetHostClockFrequency();records[i].phase=atomic_load(&phase);records[i].seq=i;
 atomic_store(&nTicks,i+1);dispatch_source_merge_data(source,1);return kCVReturnSuccess;
}
static void pump(double deadline){
 while(CACurrentMediaTime()<deadline)@autoreleasepool{
  NSEvent *ev=[NSApp nextEventMatchingMask:NSEventMaskAny untilDate:[NSDate dateWithTimeIntervalSinceNow:.001] inMode:NSDefaultRunLoopMode dequeue:YES];if(ev)[NSApp sendEvent:ev];
  [NSApp updateWindows];
 }
}
int main(int argc,char**argv){@autoreleasepool{
 setbuf(stdout,NULL); [NSApplication sharedApplication];[NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];[NSApp finishLaunching];
 NSScreen*s=[NSScreen mainScreen];NSRect a=s.visibleFrame;NSRect r=NSMakeRect(NSMaxX(a)-248,NSMinY(a)+20,228,64);
 NSPanel*panel=[[NSPanel alloc] initWithContentRect:r styleMask:NSWindowStyleMaskNonactivatingPanel|NSWindowStyleMaskBorderless backing:NSBackingStoreBuffered defer:NO];
 panel.ignoresMouseEvents=YES;panel.releasedWhenClosed=NO;panel.hidesOnDeactivate=NO;panel.hasShadow=NO;
 id<MTLDevice>d=MTLCreateSystemDefaultDevice();id<MTLCommandQueue>q=[d newCommandQueue];
 CAMetalLayer*layer=[CAMetalLayer layer];layer.device=d;layer.framebufferOnly=YES;layer.pixelFormat=MTLPixelFormatBGRA8Unorm;
 layer.maximumDrawableCount=argc>1?atoi(argv[1]):3;layer.displaySyncEnabled=YES;
 panel.contentView.wantsLayer=YES;panel.contentView.layer=layer;layer.contentsScale=s.backingScaleFactor;layer.drawableSize=CGSizeMake(228*s.backingScaleFactor,64*s.backingScaleFactor);
 NSError*err=nil;id<MTLLibrary>lib=[d newLibraryWithSource:@"#include <metal_stdlib>\nusing namespace metal;\nvertex float4 vert(uint i[[vertex_id]]){return float4(i==1?3.0:-1.0,i==2?3.0:-1.0,0,1);}fragment float4 frag(float4 p[[position]],constant float &x[[buffer(0)]]){float spot=smoothstep(0.0,18.0,18.0-abs(p.x-x));return float4(.04+.06*spot,.14+.16*spot,.21+.16*spot,1.0);}" options:nil error:&err];
 MTLRenderPipelineDescriptor*pd=[MTLRenderPipelineDescriptor new];pd.vertexFunction=[lib newFunctionWithName:@"vert"];pd.fragmentFunction=[lib newFunctionWithName:@"frag"];pd.colorAttachments[0].pixelFormat=layer.pixelFormat;
 id<MTLRenderPipelineState>ps=[d newRenderPipelineStateWithDescriptor:pd error:&err];if(!ps||!q){NSLog(@"%@",err);return 3;}
 CVDisplayLinkRef link=NULL;
 if(CVDisplayLinkCreateWithCGDisplay((CGDirectDisplayID)[s.deviceDescription[@"NSScreenNumber"] unsignedIntValue],&link))return 4;
 CVTime period=CVDisplayLinkGetNominalOutputVideoRefreshPeriod(link);
 printf("# max=%ld scale=%.1f period=%.9f buffers=%lu wall=%.6f host=%.6f\n",(long)s.maximumFramesPerSecond,s.backingScaleFactor,(double)period.timeValue/period.timeScale,(unsigned long)layer.maximumDrawableCount,NSDate.date.timeIntervalSince1970,CACurrentMediaTime());
 __block int last=-1,count=0,fail=0;
 source=dispatch_source_create(DISPATCH_SOURCE_TYPE_DATA_ADD,0,0,dispatch_get_main_queue());
 dispatch_source_set_event_handler(source,^{@autoreleasepool{
  int i=atomic_load(&nTicks)-1;if(i<0||i<=last||!atomic_load(&alive))return;last=i;
  Row*m=&records[i];if(m->phase<0)return;if((m->phase==2||m->phase==4)&&i%2)return;
  m->scheduled=1;m->start=CACurrentMediaTime();id<CAMetalDrawable>dr=[layer nextDrawable];m->drawable=CACurrentMediaTime();if(!dr){fail++;return;}
  id<MTLCommandBuffer>c=[q commandBuffer];
  MTLRenderPassDescriptor*rp=[MTLRenderPassDescriptor renderPassDescriptor];rp.colorAttachments[0].texture=dr.texture;rp.colorAttachments[0].loadAction=MTLLoadActionDontCare;rp.colorAttachments[0].storeAction=MTLStoreActionStore;
  id<MTLRenderCommandEncoder>re=[c renderCommandEncoderWithDescriptor:rp];float x=(.5+.4*sin(m->tick*2))*layer.drawableSize.width;
  [re setRenderPipelineState:ps];[re setFragmentBytes:&x length:4 atIndex:0];[re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[re endEncoding];
  [dr addPresentedHandler:^(id<MTLDrawable>p){@synchronized(layer){m->shown=p.presentedTime;m->callback=CACurrentMediaTime();}atomic_fetch_add(&shown,1);}];
  [c addCompletedHandler:^(id<MTLCommandBuffer>b){@synchronized(layer){m->completed=CACurrentMediaTime();m->st=(int)b.status;m->gpu0=b.GPUStartTime;m->gpu1=b.GPUEndTime;}atomic_fetch_add(&done,1);}];
  [c presentDrawable:dr];m->submit=CACurrentMediaTime();[c commit];count++;
 }});
 dispatch_resume(source);CVDisplayLinkSetOutputCallback(link,tick,NULL);atomic_store(&phase,-1);
 [panel orderFrontRegardless];pump(CACurrentMediaTime()+.25);
 atomic_store(&alive,1);
 if(CVDisplayLinkStart(link))return 5;
 dispatch_group_t g=dispatch_group_create();
 dispatch_group_async(g,dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^{
 @autoreleasepool{
  id<MTLCommandQueue>bg=[d newCommandQueue];CIContext*ctx=[CIContext contextWithMTLCommandQueue:bg options:@{kCIContextCacheIntermediates:@NO}];
  MTLTextureDescriptor*td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:1920 height:1080 mipmapped:NO];td.storageMode=MTLStorageModePrivate;td.usage=MTLTextureUsageShaderWrite|MTLTextureUsageShaderRead|MTLTextureUsageRenderTarget;
  id<MTLTexture>t=[d newTextureWithDescriptor:td];CGColorSpaceRef cs=CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
  while(atomic_load(&alive))@autoreleasepool{
   int p=atomic_load(&phase);if(p!=1&&p!=4){usleep(8000);continue;}
   double st=CACurrentMediaTime();CIFilter*checks=[CIFilter filterWithName:@"CICheckerboardGenerator"];[checks setDefaults];[checks setValue:@(18+atomic_load(&ciFrames)%32) forKey:@"inputWidth"];
   CIImage*img=[checks.outputImage imageByApplyingFilter:@"CIGaussianBlur" withInputParameters:@{kCIInputRadiusKey:@8}];
   id<MTLCommandBuffer>c=[bg commandBuffer];if(!img||!t||!ctx||!c){atomic_fetch_add(&ciErr,1);break;}
   [ctx render:img toMTLTexture:t commandBuffer:c bounds:CGRectMake(0,0,1920,1080) colorSpace:cs];[c commit];[c waitUntilCompleted];if(c.status!=MTLCommandBufferStatusCompleted)atomic_fetch_add(&ciErr,1);
   atomic_fetch_add(&ciFrames,1);double left=1./30-(CACurrentMediaTime()-st);if(left>0)usleep((useconds_t)(left*1e6));
  }CGColorSpaceRelease(cs);
 }});
 int order[]={0,1,2,4,3};int reverse=argc>2;
 for(int j=0;j<5;j++){
  int p=order[reverse?4-j:j];atomic_store(&phase,p);int a=atomic_load(&ciFrames);pump(CACurrentMediaTime()+3.0);
  printf("# phase=%d bg=%d ticks=%d submitted=%d\n",p,atomic_load(&ciFrames)-a,atomic_load(&nTicks),count);
 }
 atomic_store(&alive,0);CVDisplayLinkStop(link);
 double limit=CACurrentMediaTime()+1;while((atomic_load(&done)<count||atomic_load(&shown)<count)&&CACurrentMediaTime()<limit)pump(CACurrentMediaTime()+.01);
 [panel orderOut:nil];dispatch_group_wait(g,dispatch_time(DISPATCH_TIME_NOW,2*NSEC_PER_SEC));CVDisplayLinkRelease(link);dispatch_source_cancel(source);
 printf("# n=%d done=%d handlers=%d nil=%d bg_error=%d\n",count,atomic_load(&done),atomic_load(&shown),fail,atomic_load(&ciErr));
 printf("seq,phase,requested,tick,target,start,drawable,submit,gpu_start,gpu_end,completed,shown,callback,status\n");
 @synchronized(layer){for(int i=0;i<atomic_load(&nTicks);i++){Row m=records[i];printf("%d,%d,%d,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%d\n",i,m.phase,m.scheduled,m.tick,m.target,m.start,m.drawable,m.submit,m.gpu0,m.gpu1,m.completed,m.shown,m.callback,m.st);}}
 return !count||fail||atomic_load(&ciErr);
}}
