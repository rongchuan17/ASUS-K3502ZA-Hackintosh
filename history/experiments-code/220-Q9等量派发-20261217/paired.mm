#include "bands.hpp"
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <unistd.h>
#include <time.h>
#include <algorithm>
#include <atomic>
#include <dlfcn.h>
#include <dispatch/dispatch.h>
static uint64_t now(){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
#include <IOKit/IOKitLib.h>
static long long num(CFDictionaryRef dict,CFStringRef k){
 CFNumberRef n=(CFNumberRef)CFDictionaryGetValue(dict,k);long long z=-1;
 if(n&&CFGetTypeID(n)==CFNumberGetTypeID())CFNumberGetValue(n,kCFNumberLongLongType,&z);
 return z;
}

static void ownQueues(int idx){
 io_service_t root=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("IntelAccelerator"));
 if(!root)return;
 io_iterator_t it=0;
 if(!IORegistryEntryGetChildIterator(root,kIOServicePlane,&it)){
  io_registry_entry_t obj;
  while((obj=IOIteratorNext(it))){
   uint64_t idnum=0;
   if(IOObjectConformsTo(obj,"IGAccelCommandQueue")&&!IORegistryEntryGetRegistryEntryID(obj,&idnum)){
    CFMutableDictionaryRef d=NULL;
    if(!IORegistryEntryCreateCFProperties(obj,&d,NULL,0)&&d){
     auto owner=(CFStringRef)CFDictionaryGetValue(d,CFSTR("IOUserClientCreator"));
     char name[160]={};int pid=-1;
     if(owner&&CFGetTypeID(owner)==CFStringGetTypeID()&&CFStringGetCString(owner,name,sizeof name,kCFStringEncodingUTF8)&&sscanf(name,"pid %d,",&pid)==1&&pid==getpid())
      fprintf(stderr,"queue %d %llu %lld %lld\n",idx,idnum,num(d,CFSTR("lastSubmittedTime")),num(d,CFSTR("accumulatedGPUTime")));
     CFRelease(d);
    }
   }
   IOObjectRelease(obj);
  }
  IOObjectRelease(it);
 }
 IOObjectRelease(root);
}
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
kernel void other(texture2d<float,access::write> dst [[texture(0)]],constant uint4 &u [[buffer(0)]],uint2 pos [[thread_position_in_grid]]) {
 pos.y+=u.z;dst.write(pixel(pos,u.xy),pos);
}
)";
static std::atomic<uint64_t> scheduled[64],completed[64];
static unsigned pixels[1024*1024],reference[2][1024*1024];
int main(int argc,char **argv){if(argc!=2)return 1;@autoreleasepool{
 auto dev=MTLCreateSystemDefaultDevice();auto q=[dev newCommandQueue];
 NSError* err=nil;
 auto t0build=now();auto lib=[dev newLibraryWithSource:shader options:nil error:&err];
 if(!lib){NSLog(@"%@",err);return 2;}
 auto t1build=now();auto cp=[dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"other"] error:&err];
 if(!cp){NSLog(@"%@",err);return 6;}
 auto desc=[MTLRenderPipelineDescriptor new];
 desc.vertexFunction=[lib newFunctionWithName:@"vert"];desc.fragmentFunction=[lib newFunctionWithName:@"work"];
 desc.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA8Unorm;
 auto rp=[dev newRenderPipelineStateWithDescriptor:desc error:&err];
 auto t2build=now();auto td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:128 height:128 mipmapped:NO];
 td.usage=MTLTextureUsageRenderTarget|MTLTextureUsageShaderWrite;td.storageMode=MTLStorageModeShared;
 auto q2=[dev newCommandQueue];
 if(!q||!q2||!rp)return 3;
 id<MTLTexture> tex[64];
 for(unsigned j=0;j<2;j++){
  td.height=2048;tex[j]=[dev newTextureWithDescriptor:td];if(!tex[j])return 3;
 }
 static unsigned out[128*2048];
 using Stats=void(*)(uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*);
 using Split=void(*)(uint64_t*,uint64_t*,uint64_t*);
 auto handle=dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",RTLD_LAZY|RTLD_NOLOAD);
 if(!handle){fprintf(stderr,"no loaded handle %s\n",dlerror());return 11;}
 auto stats=(Stats)dlsym(handle,"v9mtlinitfix_get_v49_stats");
 auto splitStats=(Split)dlsym(handle,"v9mtlinitfix_get_stats");
 if(!stats||!splitStats)return 10;
 const int order[12]={1,4,4,1,4,1,1,4,1,4,4,1};
 const unsigned loops=atoi(argv[1]);if(loops!=1536)return 9;
 fprintf(stderr,"compile and pipelines ns %llu %llu\n",t1build-t0build,t2build-t1build);
 puts("ready");fflush(stdout);
 for(int i=-1;i<12;i++)@autoreleasepool{
  if(getchar()!=103)return 15;
  int mode=i<0?1:order[i],parts=1;
  id<MTLCommandBuffer> cb[5];
  memset(out,0xA5,sizeof(out));
  for(int j=0;j<2;j++)[tex[j] replaceRegion:MTLRegionMake2D(0,0,128,(2048)) mipmapLevel:0 withBytes:out bytesPerRow:512];
  uint64_t encoded=now();
  unsigned seed=i<0?1:2+i/2;
  cb[0]=[q2 commandBuffer];{
  auto e=[cb[0] computeCommandEncoder];
  if(!e || cp.maxTotalThreadsPerThreadgroup<128)return 16;
  [e setComputePipelineState:cp];[e setTexture:tex[0] atIndex:0];
  if(!bands::encode(2048,8,mode,[&](bands::Slice tile){
   unsigned u[4]={loops,seed,tile.row,0};
   [e setBytes:u length:sizeof(u) atIndex:0];
   [e dispatchThreads:MTLSizeMake(128,tile.count,1) threadsPerThreadgroup:MTLSizeMake(16,8,1)];
  }))return 17;
  [e endEncoding];
  }
  cb[4]=[q commandBuffer];auto p=[MTLRenderPassDescriptor renderPassDescriptor];auto a=p.colorAttachments[0];
  a.texture=tex[1];a.loadAction=MTLLoadActionDontCare;a.storeAction=MTLStoreActionStore;
  auto e=[cb[4] renderCommandEncoderWithDescriptor:p];unsigned u[2]={loops/2,seed+64};
  [e setRenderPipelineState:rp];[e setFragmentBytes:u length:sizeof(u) atIndex:0];
  [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[e endEncoding];
  uint64_t w0,t0,w1,t1,s0,s1,d0,d1;
  stats(nullptr,nullptr,nullptr,&w0,&t0);splitStats(&d0,&s0,nullptr);
  auto launch=now();
  [cb[0] commit];
  auto renderLaunch=now();
  [cb[4] commit];
  auto second=now();
  
  
  auto ret=now();[cb[4] waitUntilCompleted];auto render=now();
  for(int k=0;k<parts;k++)[cb[k] waitUntilCompleted];
  auto end=now();fprintf(stderr,"renderLaunch %d %llu\n",i,renderLaunch);
  stats(nullptr,nullptr,nullptr,&w1,&t1);splitStats(&d1,&s1,nullptr);
  if(w1!=w0||t1!=t0||s1!=s0||d1!=d0||end-launch>50000000)return 12;
  for(int k=0;k<=4;k++)if(k<parts||k==4){
   if(cb[k].status!=4||cb[k].error)return 5;
  }
  for(unsigned j=0;j<2;j++){
   [tex[j] getBytes:out bytesPerRow:512 fromRegion:MTLRegionMake2D(0,0,128,(2048)) mipmapLevel:0];
   if(i>=0 && i%2 && memcmp(reference[j],out,(262144)*sizeof(unsigned)))return 8;
   memcpy(reference[j],out,(262144)*sizeof(unsigned));
   for(unsigned pos=unsigned(i+1)%113;pos<(262144);pos+=(1807)){
    unsigned x=pos%128+(pos/128<<10)+(seed+64*j)*1048576u;
    for(unsigned k=0;k<(j?loops/2:loops);k++)x=(x^(x>>13))*1664525u+1013904223u;
    if(out[pos]!=x)return 7;
   }
  }
  for(int j=0;j<=4;j++)if(j<parts||j==4)fprintf(stderr,"cb %d %d %llu %llu\n",i,j,(uint64_t)(cb[j].GPUStartTime*1e9),(uint64_t)(cb[j].GPUEndTime*1e9));
  fprintf(stderr,"second %d %llu\n",i,second);ownQueues(i);
  printf("%d %d %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu\n",i,mode,encoded,launch,ret,render,end,w1-w0,(uint64_t)(cb[0].GPUStartTime*1e9),(uint64_t)(cb[parts-1].GPUEndTime*1e9),(uint64_t)(cb[4].GPUStartTime*1e9),(uint64_t)(cb[4].GPUEndTime*1e9));fflush(stdout);
 }
 return 0;
}}
