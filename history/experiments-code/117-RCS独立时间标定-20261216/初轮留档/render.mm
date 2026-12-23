#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <unistd.h>
#include <time.h>
#include <algorithm>
#include <atomic>
static uint64_t now(){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
static NSString* shader=@R"(
#include <metal_stdlib>
using namespace metal;
vertex float4 vert(uint i [[vertex_id]]) {
 const float2 p[3]={float2(-1,-1),float2(3,-1),float2(-1,3)};
 return float4(p[i],0,1);
}
fragment float4 work(float4 p [[position]],constant uint2 &u [[buffer(0)]]) {
 float4 v=fract(p.xyxy*float4(.003,.001,.007,.005)+.013*float(u.y));
 for (uint j=0;j<u.x;j++) v=fract(v.wxyz*1.019f+v*.211f+.1303f);
 return float4(v.xyz,1.f);
}
)";
static std::atomic<uint64_t> scheduled[64],completed[64];
int main(){@autoreleasepool{
 auto dev=MTLCreateSystemDefaultDevice();auto q=[dev newCommandQueue];
 NSError* err=nil;
 auto lib=[dev newLibraryWithSource:shader options:nil error:&err];
 if(!lib){NSLog(@"%@",err);return 2;}
 auto desc=[MTLRenderPipelineDescriptor new];
 desc.vertexFunction=[lib newFunctionWithName:@"vert"];desc.fragmentFunction=[lib newFunctionWithName:@"work"];
 desc.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA8Unorm;
 auto rp=[dev newRenderPipelineStateWithDescriptor:desc error:&err];
 auto td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:1024 height:1024 mipmapped:NO];
 td.usage=MTLTextureUsageRenderTarget;td.storageMode=MTLStorageModePrivate;
 auto img=[dev newTextureWithDescriptor:td];
 if(!img||!q||!rp)return 3;
 auto p=[MTLRenderPassDescriptor renderPassDescriptor];
 auto a=p.colorAttachments[0];a.texture=img;a.loadAction=MTLLoadActionDontCare;a.storeAction=MTLStoreActionStore;
 unsigned loops=32;
 for(int i=0;i<36;i++)@autoreleasepool{
  usleep(6000+(i*1543)%6901);
  auto b=[q commandBuffer];auto e=[b renderCommandEncoderWithDescriptor:p];
  unsigned u[2]={loops,unsigned(i)};
  [e setRenderPipelineState:rp];[e setFragmentBytes:u length:sizeof(u) atIndex:0];
  [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[e endEncoding];
  [b addScheduledHandler:^(id<MTLCommandBuffer>){scheduled[i]=now();}];
  [b addCompletedHandler:^(id<MTLCommandBuffer>){completed[i]=now();}];
  auto t=now();[b commit];auto r=now();[b waitUntilCompleted];auto f=now();
  uint64_t gs=b.GPUStartTime*1e9,ge=b.GPUEndTime*1e9;
  printf("%d %u %llu %llu %llu %llu %llu %llu %llu %llu %llu %ld\n",i,loops,t,r,(uint64_t)(b.kernelStartTime*1e9),(uint64_t)(b.kernelEndTime*1e9),scheduled[i].load(),gs,ge,completed[i].load(),f,(long)b.status);fflush(stdout);
  if(b.error||b.status!=MTLCommandBufferStatusCompleted||!gs||ge<=gs||!completed[i]||!scheduled[i])return 4;
  if(ge-gs>30000000)return 5;
  if(i>=1){
   double target=(i%2==0)?3500000.:5200000.;
   loops=std::clamp((unsigned)(loops*std::min(2.,target/double(ge-gs))),4u,1024u);
  }
 }
 return 0;
}}
