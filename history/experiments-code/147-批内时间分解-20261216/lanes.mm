#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <unistd.h>
#include <time.h>
#include <algorithm>
#include <atomic>
#include <thread>
#include <dlfcn.h>
#include <dispatch/dispatch.h>
static uint64_t now(){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
static NSString* shader=@R"(
#include <metal_stdlib>
using namespace metal;
vertex float4 vert(uint i [[vertex_id]]) {
 const float2 p[3]={float2(-1,-1),float2(3,-1),float2(-1,3)};
 return float4(p[i],0,1);
}
inline float4 pixel(uint2 pos,uint2 u) {
 uint x=pos.x+(pos.y<<10)+u.y*1048576u;
 for(uint j=0;j<u.x;++j) x=(x^(x>>13))*1664525u+1013904223u;
 return float4(uint4(x,x>>8,x>>16,x>>24)&255u)/255.f;
}
fragment float4 work(float4 p [[position]],constant uint2 &u [[buffer(0)]]) {
 return pixel(uint2(p.xy),u);
}
kernel void other(texture2d<float,access::write> dst [[texture(0)]],constant uint2 &u [[buffer(0)]],uint2 pos [[thread_position_in_grid]]) {
 dst.write(pixel(pos,u),pos);
}
)";
static std::atomic<uint64_t> scheduled[64],completed[64];
static unsigned pixels[1024*1024],reference[2][1024*1024];
int main(int argc,char **argv){if(argc!=2)return 1;@autoreleasepool{
 auto dev=MTLCreateSystemDefaultDevice();auto q=[dev newCommandQueue];
 NSError* err=nil;
 auto lib=[dev newLibraryWithSource:shader options:nil error:&err];
 if(!lib){NSLog(@"%@",err);return 2;}
 auto cp=[dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"other"] error:&err];
 if(!cp){NSLog(@"%@",err);return 6;}
 auto desc=[MTLRenderPipelineDescriptor new];
 desc.vertexFunction=[lib newFunctionWithName:@"vert"];desc.fragmentFunction=[lib newFunctionWithName:@"work"];
 desc.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA8Unorm;
 auto rp=[dev newRenderPipelineStateWithDescriptor:desc error:&err];
 auto td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:128 height:128 mipmapped:NO];
 td.usage=MTLTextureUsageRenderTarget|MTLTextureUsageShaderWrite;td.storageMode=MTLStorageModeShared;
 auto q2=[dev newCommandQueue];
 if(!q||!q2||!rp)return 3;
 id<MTLTexture> tex[64];
 for(unsigned j=0;j<64;j++){
  tex[j]=[dev newTextureWithDescriptor:td];if(!tex[j])return 3;
 }
 static unsigned out[128*128];
 using Stats=void(*)(uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*);
 using Split=void(*)(uint64_t*,uint64_t*,uint64_t*);
 auto handle=dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",RTLD_LAZY|RTLD_NOLOAD);
 if(!handle){fprintf(stderr,"no loaded handle %s\n",dlerror());return 11;}
 auto stats=(Stats)dlsym(handle,"v9mtlinitfix_get_v49_stats");
 auto splitStats=(Split)dlsym(handle,"v9mtlinitfix_get_stats");
 if(!stats||!splitStats)return 10;
 for(int i=0;i<13;i++)@autoreleasepool{
  usleep(150000);
  constexpr int modes[]={0,0,0,0,1,2,4,3,3,4,2,1,2,3,1,4,4,1,3,2,0,0,0,0};
  int sizes[]={11,32,33,64};int N=32;
  constexpr int seq[]={0,1,2,3,2,0,3,1,3,2,1,0};
  int mode=i?seq[atoi(argv[1])?12-i:i-1]:0;auto start=now();
  if(!q||!q2)return 8;
  if(mode==4)for(auto& t:tex){t=[dev newTextureWithDescriptor:td];if(!t)return 9;}
  auto ready=now();uint64_t enc[64];
  id<MTLCommandBuffer> cb[64];
  auto encode=[&](unsigned lo,unsigned hi)->int{
   @autoreleasepool {
  for(unsigned j=lo;j<hi;j++){
   enc[j]=now();cb[j]=[(j<(N+1)/2?q2:q) commandBuffer];
   unsigned u[2]={64u,unsigned(i)*64+j};
   if(j<(N+1)/2){
    auto ce=[cb[j] computeCommandEncoder];if(!ce)return 4;
    [ce setComputePipelineState:cp];[ce setTexture:tex[j] atIndex:0];[ce setBytes:u length:sizeof(u) atIndex:0];
    [ce dispatchThreads:MTLSizeMake(128,128,1) threadsPerThreadgroup:MTLSizeMake(16,8,1)];[ce endEncoding];
   }else{
    auto p=[MTLRenderPassDescriptor renderPassDescriptor];
    auto a=p.colorAttachments[0];a.texture=tex[j];a.loadAction=MTLLoadActionDontCare;a.storeAction=MTLStoreActionStore;
    auto e=[cb[j] renderCommandEncoderWithDescriptor:p];if(!e)return 4;
    [e setRenderPipelineState:rp];[e setFragmentBytes:u length:sizeof(u) atIndex:0];
    [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[e endEncoding];
   }
   scheduled[j]=0;
   [cb[j] addScheduledHandler:^(id<MTLCommandBuffer>){scheduled[j]=now();}];
   completed[j]=0;
   [cb[j] addCompletedHandler:^(id<MTLCommandBuffer>){completed[j]=now();}];
  }
   }
   return 0;
  };
  int split=(N+1)/2;
  int result[2]={0,0};
  auto run=[&](size_t k){result[k]=k?encode(split,N):encode(0,split);};
  if(argc>1)dispatch_apply(2,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^(size_t k){run(k);});
  else {run(0);run(1);}
  if(result[0]||result[1])return 4;
  uint64_t ts[32],te[32],w0,t0,s0,d0,w1,t1,s1,d1;
  stats(nullptr,nullptr,nullptr,&w0,&t0);splitStats(&d0,&s0,nullptr);
  auto submit=[&](int j){ts[j]=now();[cb[j] commit];te[j]=now();};
  auto lane=[&](size_t k){@autoreleasepool{
    for(int j=k*split;j<(k+1)*split;j++)submit(j);
  }};
  auto launch=now();
  uint64_t release=launch;
  if(mode==3){
   auto gate=dispatch_semaphore_create(0);
   auto readySubmit=dispatch_semaphore_create(0);
   int worker=atoi(argv[1])?1:0;
   std::thread peer([&]{
    dispatch_semaphore_signal(readySubmit);
    dispatch_semaphore_wait(gate,DISPATCH_TIME_FOREVER);
    lane(worker);
   });
   dispatch_semaphore_wait(readySubmit,DISPATCH_TIME_FOREVER);
   release=now();
   dispatch_semaphore_signal(gate);
   lane(1-worker);
   peer.join();
  }else for(int k=0;k<N;k++)submit(mode==0?k:mode==1?(k+split)%N:k/2+(k%2)*split);
  stats(nullptr,nullptr,nullptr,&w1,&t1);splitStats(&d1,&s1,nullptr);
  if(t1!=t0||s1!=s0||d1!=d0)return 12;
  for(int j=0;j<N;j++){[cb[j] waitUntilCompleted];if(!completed[j]||cb[j].status!=4||cb[j].error)return 5;}
  auto f=now();
  if(f-launch>50000000)return 6;
  for(unsigned j=0;j<N;j++){
   [tex[j] getBytes:out bytesPerRow:512 fromRegion:MTLRegionMake2D(0,0,128,128) mipmapLevel:0];
   for(unsigned pos=(i*43+j)%239;pos<128u*128u;pos+=239){
    unsigned x=pos%128+(pos/128<<10)+(i*64u+j)*1048576u;
    for(int k=0;k<64;k++)x=(x^(x>>13))*1664525u+1013904223u;
    if(out[pos]!=x){fprintf(stderr,"wrong %d %u %u %x %x\n",i,j,pos,x,out[pos]);return 7;}
   }
  }
  for(int j=0;j<N;j++){
   printf("%d %d %d %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu\n",i,mode,j,start,ready,enc[j],ts[j],te[j],(uint64_t)(cb[j].kernelStartTime*1e9),(uint64_t)(cb[j].kernelEndTime*1e9),scheduled[j].load(),completed[j].load(),f,(uint64_t)(cb[j].GPUStartTime*1e9),(uint64_t)(cb[j].GPUEndTime*1e9),launch,w1-w0,release);
  }
  fflush(stdout);
 }
 return 0;
}}
