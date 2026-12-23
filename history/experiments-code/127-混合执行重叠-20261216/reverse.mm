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
int main(){@autoreleasepool{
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
 auto td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:1024 height:1024 mipmapped:NO];
 td.usage=MTLTextureUsageRenderTarget|MTLTextureUsageShaderWrite;td.storageMode=MTLStorageModeShared;
 id<MTLTexture> tex[3];
 tex[0]=[dev newTextureWithDescriptor:td];tex[1]=[dev newTextureWithDescriptor:td];
 td.width=64;td.height=64;tex[2]=[dev newTextureWithDescriptor:td];
 auto ui=[dev newCommandQueue];auto q2=[dev newCommandQueue];
 if(!tex[0]||!tex[1]||!tex[2]||!q||!q2||!ui||!rp)return 3;
 if(![dev supportsCounterSampling:MTLCounterSamplingPointAtDispatchBoundary])return 10;
 auto cd=[MTLCounterSampleBufferDescriptor new];
 for(id<MTLCounterSet> cs in dev.counterSets)if([cs.name isEqual:MTLCommonCounterSetTimestamp])cd.counterSet=cs;
 cd.sampleCount=2;cd.storageMode=MTLStorageModeShared;
 id<MTLCounterSampleBuffer> sb[3];
 for(int j=0;j<3;j++){sb[j]=[dev newCounterSampleBufferWithDescriptor:cd error:&err];if(!sb[j])return 11;}
 for(int i=0;i<24;i++)@autoreleasepool{
  usleep(34000+(i*157)%5000);
  static const unsigned modes[]={0,1,2,2,1,0,0,1,2,1,2,0,2,0,1,0,2,1,2,1,0,1,0,2};
  unsigned split=2;bool reverse=!(i%4==1 || i%4==2);
  unsigned id0=i*2;
  auto first=[q commandBuffer];auto last=split?[q2 commandBuffer]:first;
  auto marker=[ui commandBuffer];
  for(int j=0;j<3;j++){
   auto cb=j==0?first:j==1?last:marker;
   unsigned u[2]={j==2?1u:128u,unsigned(i/2)*3+unsigned(j)};
   if(split==2 && j==1){
    auto ce=[cb computeCommandEncoder];[ce setComputePipelineState:cp];[ce setTexture:tex[j] atIndex:0];[ce setBytes:u length:sizeof(u) atIndex:0];
    [ce dispatchThreads:MTLSizeMake(1024,1024,1) threadsPerThreadgroup:MTLSizeMake(16,8,1)];[ce endEncoding];continue;
   }
   auto p=[MTLRenderPassDescriptor renderPassDescriptor];
   auto a=p.colorAttachments[0];a.texture=tex[j];a.loadAction=MTLLoadActionDontCare;a.storeAction=MTLStoreActionStore;
   auto e=[cb renderCommandEncoderWithDescriptor:p];

   [e setRenderPipelineState:rp];[e setFragmentBytes:u length:sizeof(u) atIndex:0];
   [e sampleCountersInBuffer:sb[j] atSampleIndex:0 withBarrier:YES];[e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[e sampleCountersInBuffer:sb[j] atSampleIndex:1 withBarrier:YES];[e endEncoding];
  }
  [first addCompletedHandler:^(id<MTLCommandBuffer>){scheduled[id0]=now();}];
  [last addCompletedHandler:^(id<MTLCommandBuffer>){completed[id0]=now();}];
  [marker addCompletedHandler:^(id<MTLCommandBuffer>){completed[id0+1]=now();}];
  MTLTimestamp c,g0,g1;
  auto l=now();[dev sampleTimestamps:&c gpuTimestamp:&g0];auto h=now();
  auto t=now();if(reverse)[last commit];else [first commit];auto second=now();if(reverse)[first commit];else [last commit];usleep(1000);auto m=now();[marker commit];auto r=now();
  [marker waitUntilCompleted];[last waitUntilCompleted];[first waitUntilCompleted];auto f=now();
  if(first.error||last.error||marker.error||first.status!=4||last.status!=4||marker.status!=4||!completed[id0]||!completed[id0+1]||!scheduled[id0])return 4;
  auto L=now();[dev sampleTimestamps:&c gpuTimestamp:&g1];auto H=now();
  printf("%llu %llu %llu %llu %llu %llu ",l,h,g0,L,H,g1);
  for(int j=0;j<3;j++){
   if(j==1 && split==2){printf("%llu 0 ",second);continue;}
   auto data=[sb[j] resolveCounterRange:NSMakeRange(0,2)];
   if(data.length!=16)return 12;
   auto v=(const uint64_t*)data.bytes;
   printf("%llu %llu ",v[0],v[1]);
  }
  printf("%d %d %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu\n",i,int(reverse),t,m,r,scheduled[id0].load(),completed[id0].load(),completed[id0+1].load(),f,(uint64_t)(first.GPUStartTime*1e9),(uint64_t)(last.GPUStartTime*1e9),(uint64_t)(marker.GPUStartTime*1e9));fflush(stdout);
  if(f-t>40000000)return 5;
  [tex[2] getBytes:pixels bytesPerRow:256 fromRegion:MTLRegionMake2D(0,0,64,64) mipmapLevel:0];
  for(unsigned pos=0;pos<4096;pos++){
   unsigned x=(pos%64)+(pos/64)*1024+((i/2)*3u+2)*1048576u;
   x=(x^(x>>13))*1664525u+1013904223u;
   if(pixels[pos]!=x)return 14;
  }
  for(unsigned j=0;j<2;j++){
   [tex[j] getBytes:pixels bytesPerRow:4096 fromRegion:MTLRegionMake2D(0,0,1024,1024) mipmapLevel:0];
   for(unsigned pos=(i*43+j)%239;pos<1024u*1024u;pos+=239){
    unsigned x=pos+((i/2)*3u+j)*1048576u;
    for(unsigned k=0;k<128;k++)x=(x^(x>>13))*1664525u+1013904223u;
    if(pixels[pos]!=x){fprintf(stderr,"wrong %d %u %u %x %x\n",i,j,pos,x,pixels[pos]);return 7;}
   }
   if(i%2==0)memcpy(reference[j],pixels,sizeof pixels);
   else if(memcmp(reference[j],pixels,sizeof pixels))return 8;
  }
 }
 return 0;
}}
