// A bounded CPU-only delay in this test's completion callbacks keeps 10 ordinary
// RCS submissions in the tracking table. No GPU wait, event or fence is held.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <dlfcn.h>
#include <vector>
#include <time.h>
using U=uint64_t;
static double now(){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW)*1e-6;}
static NSString *src=@R"(
#include <metal_stdlib>
using namespace metal;
vertex float4 vs(uint i [[vertex_id]]) {
 const float2 p[3]={float2(-1,-1),float2(3,-1),float2(-1,3)};
 return float4(p[i],0,1);
}
fragment float4 fs(){return float4(.25,.5,.75,1);}
)";
int main(int argc,char **argv){@autoreleasepool{
 if(argc!=2)return 2;
 auto dev=MTLCreateSystemDefaultDevice();NSError *err=nil;
 auto lib=[dev newLibraryWithSource:src options:nil error:&err];
 auto pd=[MTLRenderPipelineDescriptor new];
 pd.vertexFunction=[lib newFunctionWithName:@"vs"];pd.fragmentFunction=[lib newFunctionWithName:@"fs"];
 pd.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA8Unorm;
 auto ps=[dev newRenderPipelineStateWithDescriptor:pd error:&err];if(!ps)return 3;
 auto td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:32 height:32 mipmapped:NO];
 td.usage=MTLTextureUsageRenderTarget;td.storageMode=MTLStorageModePrivate;
 const char *path=getenv("V9MTL_STATS_PATH");
 void *drv=dlopen(path?path:"/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",RTLD_NOLOAD|RTLD_LAZY);
 if(!drv)return 4;
 auto pace=(void(*)(U*,U*,U*,U*,U*))dlsym(drv,"v9mtlinitfix_get_v49_stats");
 auto tracker=(void(*)(U*,U*,U*,U*))dlsym(drv,"v9mtlinitfix_get_tracking_stats");
 auto hand=(void(*)(U*,U*))dlsym(drv,"v9mtlinitfix_get_dependency_stats");
 if(!pace||!tracker||!hand)return 5;
 FILE *fp=fopen(argv[1],"wx");if(!fp)return 6;
 fprintf(fp,"trial,marker,observed,waits,enter,trigger,enqueued,returned,handler_exit,err,tracked,pace_tmo,split_tmo,oom,pending,active\n");
 int failures=0;
 for(int i=0;i<24;i++)@autoreleasepool{
  bool signal=(i%4==1||i%4==2);
  id<MTLCommandQueue> queues[3];
  id<MTLTexture> tex[3];
  for(int j=0;j<3;j++){queues[j]=[dev newCommandQueue];tex[j]=[dev newTextureWithDescriptor:td];if(!tex[j]||!queues[j])return 7;}
  std::vector<id<MTLCommandBuffer>> cbs;
  for(int k=0;k<12;k++){
   int qi=(k<4||k==10)?0:(k==11?2:1);
   id<MTLCommandBuffer> cb=[queues[qi] commandBuffer];
   auto rp=[MTLRenderPassDescriptor renderPassDescriptor];rp.colorAttachments[0].texture=tex[qi];
   rp.colorAttachments[0].loadAction=MTLLoadActionDontCare;rp.colorAttachments[0].storeAction=MTLStoreActionStore;
   auto re=[cb renderCommandEncoderWithDescriptor:rp];[re setRenderPipelineState:ps];
   [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[re endEncoding];cbs.push_back(cb);
  }
  U p0=0,p1=0,to0=0,to1=0,ct0=0,ct1=0;
  pace(nullptr,nullptr,nullptr,&p0,&to0);hand(nullptr,&ct0);
  auto hold=dispatch_semaphore_create(0);
  __block double released=0,entered=0,returned=0;
  for(int k:{0,4}){
   id<MTLCommandBuffer> cb=cbs[k];
   [cb addCompletedHandler:^(id<MTLCommandBuffer> b){
    dispatch_semaphore_wait(hold,dispatch_time(DISPATCH_TIME_NOW,14*NSEC_PER_MSEC));
    if(k==0)released=now();
   }];
  }
  for(int k=0;k<10;k++) [cbs[k] commit];
  id<MTLCommandBuffer> test=cbs[10],marker=cbs[11];
  auto done=dispatch_semaphore_create(0);
  dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
   entered=now();[test commit];returned=now();dispatch_semaphore_signal(done);
  });
  double t0=now();
  do{pace(nullptr,nullptr,nullptr,&p1,nullptr);if(p1>p0)break;usleep(60);}while(now()-t0<5);
  bool observed=p1>p0;
  double trigger=now();if(signal)[marker enqueue];double enqueued=now();
  if(dispatch_semaphore_wait(done,dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC)))return 8;
  dispatch_semaphore_signal(hold);dispatch_semaphore_signal(hold);
  [marker commit];
  int errors=0;
  for(id<MTLCommandBuffer> cb:cbs){[cb waitUntilCompleted];errors+=cb.status!=4||cb.error!=nil;}
  U live=0,pending=0,oom=0,sto=0;
  tracker(&live,&pending,&oom,&sto);pace(nullptr,nullptr,nullptr,&p1,&to1);hand(nullptr,&ct1);
  fprintf(fp,"%d,%d,%d,%llu,%.6f,%.6f,%.6f,%.6f,%.6f,%d,%llu,%llu,%llu,%llu,%llu,%llu\n",i,signal,observed,p1-p0,entered,trigger,enqueued,returned,released,errors,ct1-ct0,to1-to0,sto,oom,pending,live);
  failures+=errors||ct1-ct0!=12||to1!=to0||sto||oom||live||pending;
 }
 if(fclose(fp))return 9;
 printf("ENQUEUE failures=%d\n",failures);return failures?10:0;
}}
