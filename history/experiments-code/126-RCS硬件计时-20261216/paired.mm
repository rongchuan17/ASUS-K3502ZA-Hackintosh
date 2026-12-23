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
 auto cd=[MTLCounterSampleBufferDescriptor new];
 for(id<MTLCounterSet> cs in dev.counterSets)if([cs.name isEqual:MTLCommonCounterSetTimestamp])cd.counterSet=cs;
 cd.sampleCount=2;cd.storageMode=MTLStorageModeShared;
 auto sb=[dev newCounterSampleBufferWithDescriptor:cd error:&err];
 if(!sb){NSLog(@"%@",err);return 8;}
 unsigned loops=64;
 for(int i=0;i<32;i++)@autoreleasepool{
  usleep(24000+(i*1543)%6901);
  bool timed=(i%4==0 || i%4==3);
  MTLTimestamp c0,g0,c1,g1;
  auto l=now();[dev sampleTimestamps:&c0 gpuTimestamp:&g0];auto h=now();
  auto b=[q commandBuffer];auto e=[b renderCommandEncoderWithDescriptor:p];
  unsigned u[2]={loops,unsigned(i)};
  [e setRenderPipelineState:rp];[e setFragmentBytes:u length:sizeof(u) atIndex:0];
  if(timed)[e sampleCountersInBuffer:sb atSampleIndex:0 withBarrier:YES];
  [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];if(timed)[e sampleCountersInBuffer:sb atSampleIndex:1 withBarrier:YES];[e endEncoding];
  [b addScheduledHandler:^(id<MTLCommandBuffer>){scheduled[i]=now();}];
  [b addCompletedHandler:^(id<MTLCommandBuffer>){completed[i]=now();}];
  auto t=now();[b commit];auto r=now();[b waitUntilCompleted];auto f=now();
  auto l1=now();[dev sampleTimestamps:&c1 gpuTimestamp:&g1];auto h1=now();
  auto data=[sb resolveCounterRange:NSMakeRange(0,2)];
  if(data.length!=16)return 9;
  const auto *v=(const uint64_t*)data.bytes;
  printf("%llu %llu %llu %llu %llu %llu %llu %llu %llu %llu ",l,h,c0,g0,l1,h1,c1,g1,timed?v[0]:0ULL,timed?v[1]:0ULL);
  uint64_t gs=b.GPUStartTime*1e9,ge=b.GPUEndTime*1e9;
  printf("%d %u %llu %llu %llu %llu %llu %llu %llu %llu %llu %ld\n",i,loops,t,r,(uint64_t)(b.kernelStartTime*1e9),(uint64_t)(b.kernelEndTime*1e9),scheduled[i].load(),gs,ge,completed[i].load(),f,(long)b.status);fflush(stdout);
  if(b.error||b.status!=MTLCommandBufferStatusCompleted||!gs||ge<=gs||!completed[i]||!scheduled[i])return 4;
  if(f-t>25000000 || ge-gs>15000000)return 5;
  static constexpr unsigned pattern[]={64,64,96,96,96,96,64,64};
  loops=pattern[(i+1)%8];
 }
 return 0;
}}
