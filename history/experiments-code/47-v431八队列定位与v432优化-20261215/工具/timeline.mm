// Correctness and concurrency for alternating render and compute work.
// Each queue owns its own resources. Every sampled pixel depends on the previous batch.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <dlfcn.h>
#include <atomic>
#include <vector>
#include <algorithm>
#include <time.h>
using U=uint64_t;
static double ms(){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW)*1e-6;}
static NSString *src=@R"(
#include <metal_stdlib>
using namespace metal;
vertex float4 vert(uint i [[vertex_id]]) {
    const float2 xy[3]={float2(-1,-1),float2(3,-1),float2(-1,3)};
    return float4(xy[i],0,1);
}
fragment float4 paint(device const uint *history [[buffer(0)]],constant uint &i [[buffer(1)]]) {
    uint v=(history[i]*17u + i + 31u)&255u;
    return float4(float(v)/255.0f,0.25f,0.5f,1.0f);
}
kernel void sampleRed(texture2d<float, access::read> img [[texture(0)]],
                      device uint *history [[buffer(0)]],constant uint &i [[buffer(1)]],
                      uint t [[thread_position_in_grid]]) {
    uint2 pos=uint2((i*37u+5u)%128u,(i*13u+71u)%128u);
    history[i+1]=uint(round(img.read(pos).r*255.0f));
}
)";
struct Sample { U x[10],start,end,cpu,gs,ge; };
struct Data { std::vector<Sample> details; double time=0; int errors=0,wrong=0,checked=0; std::vector<double> commits;};
int main(int argc,char **argv){@autoreleasepool{
 if(argc!=3)return 2;
 int n=atoi(argv[1]),count=atoi(argv[2]);
 if(n<1||n>8||count<5||count>4096)return 3;
 auto dev=MTLCreateSystemDefaultDevice();
 NSError *err=nil;
 auto lib=[dev newLibraryWithSource:src options:nil error:&err];
 auto desc=[MTLRenderPipelineDescriptor new];
 desc.vertexFunction=[lib newFunctionWithName:@"vert"];desc.fragmentFunction=[lib newFunctionWithName:@"paint"];
 desc.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA8Unorm;
 auto rp=[dev newRenderPipelineStateWithDescriptor:desc error:&err];
 auto cp=[dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"sampleRed"] error:&err];
 if(!rp||!cp){NSLog(@"%@",err);return 4;}
 auto readTrace=(void(*)(U*))dlsym(RTLD_DEFAULT,"v9_profile_read");
 auto stamp=(U(*)(U))dlsym(RTLD_DEFAULT,"v9_stamp");
 if(!readTrace||!stamp)return 17;
 std::vector<Data> r(n);
 Data *data=r.data();
 auto group=dispatch_group_create();
 auto go=dispatch_semaphore_create(0);
 auto ready=dispatch_semaphore_create(0);
 for(int j=0;j<n;j++){
  auto q=[dev newCommandQueue];
  auto h=[dev newBufferWithLength:(count+1)*sizeof(uint32_t) options:MTLResourceStorageModeShared];
  auto td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:128 height:128 mipmapped:NO];
  td.usage=MTLTextureUsageShaderRead|MTLTextureUsageRenderTarget;td.storageMode=MTLStorageModePrivate;
  auto image=[dev newTextureWithDescriptor:td];
  if(!q||!h||!image)return 5;
  unsigned *history=(unsigned*)h.contents;
  history[0]=17+j*13;
  std::fill(history+1,history+count+1,0xdeadbeef);
  dispatch_group_async(group,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
   Data &result=data[j];result.commits.reserve(2*count);result.details.resize(2*count);
   auto record=[&](id<MTLCommandBuffer> cb,int i) {
      auto &s=result.details[i];
      U cpu=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID);
      s.start=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
      [cb commit];
      s.end=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
      s.cpu=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID)-cpu;
      readTrace(s.x);
      result.commits.push_back((s.end-s.start)*1e-6);
   };
   dispatch_semaphore_signal(ready);
   dispatch_semaphore_wait(go,DISPATCH_TIME_FOREVER);
   const double start=ms();
   for(int k=0;k<count;k++)@autoreleasepool{
    unsigned idx=k;
    id<MTLCommandBuffer> a=[q commandBuffer];
    auto pass=[MTLRenderPassDescriptor renderPassDescriptor];pass.colorAttachments[0].texture=image;
    pass.colorAttachments[0].loadAction=MTLLoadActionDontCare;pass.colorAttachments[0].storeAction=MTLStoreActionStore;
    auto re=[a renderCommandEncoderWithDescriptor:pass];
    [re setRenderPipelineState:rp];[re setFragmentBuffer:h offset:0 atIndex:0];[re setFragmentBytes:&idx length:4 atIndex:1];
    [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[re endEncoding];
    record(a,2*k);
    id<MTLCommandBuffer> b=[q commandBuffer];auto ce=[b computeCommandEncoder];
    [ce setComputePipelineState:cp];[ce setTexture:image atIndex:0];[ce setBuffer:h offset:0 atIndex:0];[ce setBytes:&idx length:4 atIndex:1];
    [ce dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];[ce endEncoding];
    record(b,2*k+1);
    [b waitUntilCompleted];[a waitUntilCompleted];
    result.details[k*2].gs=(U)(a.GPUStartTime*1e9);
    result.details[k*2].ge=(U)(a.GPUEndTime*1e9);
    result.errors+=(a.status!=MTLCommandBufferStatusCompleted||b.status!=MTLCommandBufferStatusCompleted||a.error||b.error);
    result.checked+=2;
    if(result.errors)break;
   }
   result.time=ms()-start;
   unsigned expect=17+j*13;
   for(int k=0;k<count;k++){expect=(expect*17+k+31)&255u;result.wrong+=history[k+1]!=expect;}
  });
 }
 for(int i=0;i<n;i++)if(dispatch_semaphore_wait(ready,dispatch_time(DISPATCH_TIME_NOW,5*NSEC_PER_SEC)))return 6;
 double t0=ms();
 for(int i=0;i<n;i++)dispatch_semaphore_signal(go);
 if(dispatch_group_wait(group,dispatch_time(DISPATCH_TIME_NOW,30*NSEC_PER_SEC)))return 7;
 double elapsed=ms()-t0;
 int wrong=0,errors=0,checked=0;
 std::vector<double> lat;
 for(auto &part:r){wrong+=part.wrong;errors+=part.errors;checked+=part.checked;lat.insert(lat.end(),part.commits.begin(),part.commits.end());}
 for(int j=0;j<n;j++)for(int k=0;k<2*count;k++){
    auto &a=r[j].details[k];
    printf("T %d %d %llu %llu %llu",j,k,a.start,a.end,a.cpu);
    for(int i=0;i<8;i++)printf(" %llu",a.x[i]);
    printf(" %llu %llu",a.x[8],stamp(a.x[8]));printf(" %llu %llu",a.gs,a.ge);puts("");
 }
 std::sort(lat.begin(),lat.end());
 const char *path=getenv("V9MTL_STATS_PATH");
 void *drv=dlopen(path?path:"/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",RTLD_NOLOAD|RTLD_LAZY);
 if(!drv)return 9;
 auto split=(void(*)(U*,U*,U*))dlsym(drv,"v9mtlinitfix_get_stats");
 auto dep=(void(*)(U*,U*))dlsym(drv,"v9mtlinitfix_get_dependency_stats");
 auto tracker=(void(*)(U*,U*,U*,U*))dlsym(drv,"v9mtlinitfix_get_tracking_stats");
 if(!split||!dep||!tracker)return 10;
 U waits=0,handoffs=0,oom=0,tmo=0,active=0,pending=0;
 split(nullptr,&waits,nullptr);dep(nullptr,&handoffs);tracker(&active,&pending,&oom,&tmo);
 printf("MIXED queues=%d samples=%d checked=%d errors=%d wrong=%d elapsed_ms=%.3f rate=%.2f p50=%.4f p99=%.4f max=%.4f waits=%llu handoffs=%llu oom=%llu tmo=%llu active=%llu pending=%llu\n",n,n*count,checked,errors,wrong,elapsed,1000.*count*n/elapsed,lat[lat.size()/2],lat[lat.size()*99/100],lat.back(),waits,handoffs,oom,tmo,active,pending);
 return (errors||wrong||tmo||oom||active||pending||checked!=2*n*count||handoffs!=checked||waits==0)?11:0;
}}
