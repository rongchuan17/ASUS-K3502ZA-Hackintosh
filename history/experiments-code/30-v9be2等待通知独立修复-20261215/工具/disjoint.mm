// Equal-work test for independent render and compute queues. All data is local.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <dlfcn.h>
#include <vector>
#include <algorithm>
#include <time.h>
using U=uint64_t;
static double now(){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW)*1e-6;}
static NSString *src=@R"(
#include <metal_stdlib>
using namespace metal;
uint stepX(uint x){
    for(uint i=0;i<192;i++)x=(x*1664525u+1013904223u)^(x>>13);
    return x;
}
vertex float4 vert(uint i [[vertex_id]]){
    const float2 xy[3]={float2(-1,-1),float2(3,-1),float2(-1,3)};
    return float4(xy[i],0,1);
}
fragment float4 frag(float4 p [[position]],constant uint &seed [[buffer(0)]]) {
    uint v=stepX((uint(p.x)+uint(p.y)*256)^seed);
    return float4(float(v&255u)/255.0f,0.0f,0.0f,1.0f);
}
kernel void comp(device uint *out [[buffer(0)]],constant uint &seed [[buffer(1)]],
                 uint i [[thread_position_in_grid]]){
    out[i]=stepX(i^seed);
}
)";
static unsigned ref(unsigned x){for(int i=0;i<192;i++)x=(x*1664525u+1013904223u)^(x>>13);return x;}
struct Rec {double enter,returned,completed;};
int main(int argc,char **argv){@autoreleasepool{
 if(argc!=4)return 2;
 int N=atoi(argv[1]),depth=atoi(argv[2]);if(N<16||N>8000||depth<1||depth>10)return 3;
 auto dev=MTLCreateSystemDefaultDevice();
 NSError *err=nil;
 auto lib=[dev newLibraryWithSource:src options:nil error:&err];
 if(!lib){NSLog(@"%@",err);return 4;}
 auto desc=[MTLRenderPipelineDescriptor new];
 desc.vertexFunction=[lib newFunctionWithName:@"vert"];desc.fragmentFunction=[lib newFunctionWithName:@"frag"];
 desc.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA8Unorm;
 auto rp=[dev newRenderPipelineStateWithDescriptor:desc error:&err];
 auto cp=[dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"comp"] error:&err];
 if(!rp||!cp){NSLog(@"%@",err);return 5;}
 auto td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:256 height:256 mipmapped:NO];
 td.usage=MTLTextureUsageRenderTarget;td.storageMode=MTLStorageModePrivate;
 auto image=[dev newTextureWithDescriptor:td];
 auto buf=[dev newBufferWithLength:65536*4 options:MTLResourceStorageModeShared];
 auto pixels=[dev newBufferWithLength:65536*4 options:MTLResourceStorageModeShared];
 auto render=[dev newCommandQueue];auto compute=[dev newCommandQueue];
 if(!image||!buf||!pixels||!render||!compute)return 6;
 std::vector<Rec> stamps(2*N);
 Rec *data=stamps.data();
 auto group=dispatch_group_create();
 auto go=dispatch_semaphore_create(0);
 auto ready=dispatch_semaphore_create(0);
 int errors[2]; 
 errors[0]=errors[1]=0;
 int *ep=errors;
 for(int j=0;j<2;j++){
  auto q=j?compute:render;
  dispatch_group_async(group,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
   dispatch_semaphore_signal(ready);dispatch_semaphore_wait(go,DISPATCH_TIME_FOREVER);
   std::vector<id<MTLCommandBuffer>> ring(depth);
   for(int k=0;k<N;k++)@autoreleasepool{
    int slot=k%depth;
    if(ring[slot]){
     id<MTLCommandBuffer> old=ring[slot];[old waitUntilCompleted];
     if(old.status!=4||old.error)ep[j]++;
    }
    unsigned seed=12345u+k;
    id<MTLCommandBuffer> cb=[q commandBuffer];
    if(j==0){
     auto pass=[MTLRenderPassDescriptor renderPassDescriptor];
     pass.colorAttachments[0].texture=image;pass.colorAttachments[0].loadAction=MTLLoadActionDontCare;
     pass.colorAttachments[0].storeAction=MTLStoreActionStore;
     auto re=[cb renderCommandEncoderWithDescriptor:pass];
     [re setRenderPipelineState:rp];[re setFragmentBytes:&seed length:4 atIndex:0];
     [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[re endEncoding];
    }else{
     auto ce=[cb computeCommandEncoder];[ce setComputePipelineState:cp];[ce setBuffer:buf offset:0 atIndex:0];
     [ce setBytes:&seed length:4 atIndex:1];[ce dispatchThreads:MTLSizeMake(65536,1,1) threadsPerThreadgroup:MTLSizeMake(256,1,1)];[ce endEncoding];
    }
    Rec *r=data+j*N+k;
    [cb addCompletedHandler:^(id<MTLCommandBuffer> done){r->completed=now();}];
    r->enter=now();[cb commit];r->returned=now();
    ring[slot]=cb;
   }
   for(id<MTLCommandBuffer> cb:ring){[cb waitUntilCompleted];if(cb.status!=4||cb.error)ep[j]++;}
  });
 }
 for(int j=0;j<2;j++)if(dispatch_semaphore_wait(ready,dispatch_time(DISPATCH_TIME_NOW,3*NSEC_PER_SEC)))return 7;
 double start=now();
 dispatch_semaphore_signal(go);dispatch_semaphore_signal(go);
 if(dispatch_group_wait(group,dispatch_time(DISPATCH_TIME_NOW,30*NSEC_PER_SEC)))return 8;
 double elapsed=now()-start;
 const char *path=getenv("V9MTL_STATS_PATH");
 void *drv=dlopen(path?path:"/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",RTLD_NOLOAD|RTLD_LAZY);
 if(!drv)return 9;
 auto pace=(void(*)(U*,U*,U*,U*,U*))dlsym(drv,"v9mtlinitfix_get_v49_stats");
 auto dep=(void(*)(U*,U*))dlsym(drv,"v9mtlinitfix_get_dependency_stats");
 auto tracker=(void(*)(U*,U*,U*,U*))dlsym(drv,"v9mtlinitfix_get_tracking_stats");
 if(!pace||!dep||!tracker)return 10;
 U waits=0,handoffs=0,oom=0,tmo=0,active=0,pending=0,pto=0;
 pace(nullptr,nullptr,nullptr,&waits,&pto);dep(nullptr,&handoffs);tracker(&active,&pending,&oom,&tmo);
 auto last=[render commandBuffer];auto blit=[last blitCommandEncoder];
 [blit copyFromTexture:image sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0)
 sourceSize:MTLSizeMake(256,256,1) toBuffer:pixels destinationOffset:0 destinationBytesPerRow:1024 destinationBytesPerImage:262144];
 [blit endEncoding];[last commit];[last waitUntilCompleted];if(last.status!=4||last.error)return 11;
 unsigned wrong=0;
 for(unsigned i=0;i<65536;i++){
  unsigned v=ref(i^(12345u+N-1));
  wrong+=((unsigned*)buf.contents)[i]!=v;
  wrong+=((unsigned char*)pixels.contents)[i*4]!=(v&255u);
 }
 FILE *fp=fopen(argv[3],"wx");if(!fp)return 12;
 fprintf(fp,"engine,id,enter,returned,completed\n");
 for(int j=0;j<2;j++)for(int k=0;k<N;k++){
  Rec r=data[N*j+k];
  fprintf(fp,"%d,%d,%.6f,%.6f,%.6f\n",j,k,r.enter,r.returned,r.completed);
 }
 if(fclose(fp))return 13;
 printf("DISJOINT depth=%d jobs=%d elapsed_ms=%.3f rate=%.3f err=%d wrong=%u waits=%llu pace_tmo=%llu split_tmo=%llu handoffs=%llu active=%llu pending=%llu oom=%llu\n",depth,2*N,elapsed,2000.*N/elapsed,errors[0]+errors[1],wrong,waits,pto,tmo,handoffs,active,pending,oom);
 return (errors[0]||errors[1]||wrong||oom||tmo||pending||active||handoffs!=2*N)?14:0;
}}
