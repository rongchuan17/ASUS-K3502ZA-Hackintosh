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
 id<MTLTexture> tex[3];
 tex[0]=[dev newTextureWithDescriptor:td];tex[1]=[dev newTextureWithDescriptor:td];
 td.width=64;td.height=64;tex[2]=[dev newTextureWithDescriptor:td];
 auto ui=[dev newCommandQueue];auto q2=[dev newCommandQueue];
 if(!tex[0]||!tex[1]||!tex[2]||!q||!q2||!ui||!rp)return 3;
 for(int i=0;i<30;i++)@autoreleasepool{
  usleep(23000+(i*157)%5000);
  static const unsigned modes[]={0,1,2,2,1,0};
  unsigned split=modes[i%6];
  unsigned id0=i*2;
  auto first=[q commandBuffer];auto last=split==2?[q2 commandBuffer]:split?[q commandBuffer]:first;
  auto marker=[ui commandBuffer];
  for(int j=0;j<3;j++){
   auto cb=j==0?first:j==1?last:marker;
   auto p=[MTLRenderPassDescriptor renderPassDescriptor];
   auto a=p.colorAttachments[0];a.texture=tex[j];a.loadAction=MTLLoadActionDontCare;a.storeAction=MTLStoreActionStore;
   auto e=[cb renderCommandEncoderWithDescriptor:p];
   unsigned u[2]={j==2?1u:64u,unsigned(i)*3+unsigned(j)};
   [e setRenderPipelineState:rp];[e setFragmentBytes:u length:sizeof(u) atIndex:0];
   [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[e endEncoding];
  }
  [first addCompletedHandler:^(id<MTLCommandBuffer>){scheduled[id0]=now();}];
  [last addCompletedHandler:^(id<MTLCommandBuffer>){completed[id0]=now();}];
  [marker addCompletedHandler:^(id<MTLCommandBuffer>){completed[id0+1]=now();}];
  auto t=now();[first commit];if(split)[last commit];usleep(1000);auto m=now();[marker commit];auto r=now();
  [marker waitUntilCompleted];[last waitUntilCompleted];[first waitUntilCompleted];auto f=now();
  if(first.error||last.error||marker.error||first.status!=4||last.status!=4||marker.status!=4||!completed[id0]||!completed[id0+1]||!scheduled[id0])return 4;
  printf("%d %d %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu\n",i,split,t,m,r,scheduled[id0].load(),completed[id0].load(),completed[id0+1].load(),f,(uint64_t)(first.GPUStartTime*1e9),(uint64_t)(last.GPUStartTime*1e9),(uint64_t)(marker.GPUStartTime*1e9));fflush(stdout);
  if(f-t>40000000)return 5;
 }
 return 0;
}}
