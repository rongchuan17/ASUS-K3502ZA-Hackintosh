#include <mach-o/dyld.h>
#include <sys/stat.h>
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
struct Sample {U a,b,c,d,gs,ge,cs,ce,done;};
static_assert(sizeof(Sample)==72);
static U ticks(){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
struct Data {std::vector<Sample> timeline;double time=0; int errors=0,wrong=0,checked=0; std::vector<double> commits;};
int main(int argc,char **argv){@autoreleasepool{
 if(argc!=3)return 2;
 int n=atoi(argv[1]),count=atoi(argv[2]);
 if(n<1||n>8||count%2||count<5||count>4096)return 3;
 auto dev=MTLCreateSystemDefaultDevice();
 const char *expected=getenv("V9MTL_STATS_PATH");
 unsigned total=0;
 for(unsigned i=0;i<_dyld_image_count();i++){
  const char *p=_dyld_get_image_name(i);
  if(!p||strcmp([[@(p) lastPathComponent] UTF8String],"libv9mtlinitfix.dylib"))continue;
  struct stat a,b;
  if(!expected||stat(expected,&a)||stat(p,&b)||a.st_dev!=b.st_dev||a.st_ino!=b.st_ino)return 50;
  total++;
 }
 if(total!=1)return 51;
 fprintf(stderr,"verified %s\n",expected);
 NSError *err=nil;
 auto lib=[dev newLibraryWithSource:src options:nil error:&err];
 auto desc=[MTLRenderPipelineDescriptor new];
 desc.vertexFunction=[lib newFunctionWithName:@"vert"];desc.fragmentFunction=[lib newFunctionWithName:@"paint"];
 desc.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA8Unorm;
 auto rp=[dev newRenderPipelineStateWithDescriptor:desc error:&err];
 auto cp=[dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"sampleRed"] error:&err];
 if(!rp||!cp){NSLog(@"%@",err);return 4;}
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
  if(!q||!h||!image||(image.heap!=nil)!=(getenv("V9MTL_RESOLVE_HEAP")!=NULL))return 5;
  unsigned *history=(unsigned*)h.contents;
  history[0]=17+j*13;
  std::fill(history+1,history+count+1,0xdeadbeef);
  dispatch_group_async(group,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
   Data &result=data[j];result.commits.reserve(2*count);result.timeline.resize(count);
   dispatch_semaphore_signal(ready);
   dispatch_semaphore_wait(go,DISPATCH_TIME_FOREVER);
   const double start=ms();
   for(int k=0;k<count;k+=2)@autoreleasepool{
    id<MTLCommandBuffer> a=[q commandBuffer];
    for(unsigned idx=k;idx<k+2;idx++){
    auto pass=[MTLRenderPassDescriptor renderPassDescriptor];pass.colorAttachments[0].texture=image;
    pass.colorAttachments[0].loadAction=MTLLoadActionDontCare;pass.colorAttachments[0].storeAction=MTLStoreActionStore;
    auto re=[a renderCommandEncoderWithDescriptor:pass];
    [re setRenderPipelineState:rp];[re setFragmentBuffer:h offset:0 atIndex:0];[re setFragmentBytes:&idx length:4 atIndex:1];
    [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[re endEncoding];
    auto b=a;auto ce=[b computeCommandEncoder];
    [ce setComputePipelineState:cp];[ce setTexture:image atIndex:0];[ce setBuffer:h offset:0 atIndex:0];[ce setBytes:&idx length:4 atIndex:1];
    [ce dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];[ce endEncoding];
    }
    auto startCommit=ticks();[a commit];result.commits.push_back((ticks()-startCommit)*1e-6);
    [a waitUntilCompleted];
    result.errors+=(a.status!=MTLCommandBufferStatusCompleted||a.error);
    result.checked++;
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
 U pace=0,ptmo=0;
 auto stats=(void(*)(U*,U*,U*,U*,U*))dlsym(drv,"v9mtlinitfix_get_v49_stats");
 if(!stats)return 17;
 stats(NULL,NULL,NULL,&pace,&ptmo);
 U drains=0,failed=0;
 split(&drains,nullptr,nullptr);
 auto sync=(void(*)(U*,U*,U*,U*,U*,U*,U*,U*))dlsym(drv,"v9mtl_get_v417_sync_stats");
 if(!sync)return 20;
 sync(NULL,NULL,NULL,NULL,NULL,NULL,NULL,&failed);
 printf("same checked=%d errors=%d wrong=%d elapsed_ms=%.2f drains=%llu failed=%llu waits=%llu handoffs=%llu oom=%llu tmo=%llu ptmo=%llu active=%llu pending=%llu\n",checked,errors,wrong,elapsed,drains,failed,waits,handoffs,oom,tmo,ptmo,active,pending);
 return (failed||ptmo||errors||wrong||tmo||oom||active||pending||checked!=n*count/2)?11:0;
}}
