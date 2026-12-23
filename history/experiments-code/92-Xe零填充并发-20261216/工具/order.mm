#include <unistd.h>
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
kernel void prepare(device uint *out [[buffer(0)]],constant uint &seed [[buffer(1)]]){out[0]=seed;}
kernel void sampleRed(texture2d<float, access::read> img [[texture(0)]],
                      device uint *history [[buffer(0)]],constant uint &i [[buffer(1)]],
                      uint t [[thread_position_in_grid]]) {
    uint2 pos=uint2((i*37u+5u)%128u,(i*13u+71u)%128u);
    history[i+1]=uint(round(img.read(pos).r*255.0f));
}
)";
struct Sample {U a,b,c,d,gs,ge,cs,ce,done,rs,re,ks,ke;};
static_assert(sizeof(Sample)==104);
static U ticks(){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
struct Data {std::vector<Sample> timeline;double time=0; int errors=0,wrong=0,checked=0; std::vector<double> commits;};
alignas(128) static U trace[8][16];
static std::atomic<int> arrivals;
static std::atomic<int> reached[4];
static dispatch_semaphore_t barrier[4];
#include "snapshot.h"
static std::atomic<U> scheduled[8][2];
static void stage(int which, int n) {
 if(++reached[which]==n){
  fprintf(stderr,"STAGE %d %llu\n",200+which*100,ticks());
  usleep(30000);snapshot(which);usleep(210000);
  fprintf(stderr,"STAGE %d %llu\n",201+which*100,ticks());
  for(int j=0;j<n;j++)dispatch_semaphore_signal(barrier[which]);
 }
 if(dispatch_semaphore_wait(barrier[which],dispatch_time(DISPATCH_TIME_NOW,3*NSEC_PER_SEC)))abort();
}
int main(int argc,char **argv){@autoreleasepool{
 if(argc!=3)return 2;
 int n=atoi(argv[1]),count=atoi(argv[2]);
 if(n<1||n>8||count<5||count>4096)return 3;
 fprintf(stderr,"STAGE 38 %llu\n",ticks());
 auto dev=MTLCreateSystemDefaultDevice();
 void* xe=dlopen("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib",RTLD_NOLOAD|RTLD_LAZY);
 if(!xe)return 51;
 using Stats=void(*)(U*,U*,U*,U*,U*,U*,U*,U*,U*,U*);
 auto xeStats=(Stats)dlsym(xe,"xedrv_get_cache_stats");
 if(!xeStats)return 52;
 auto readStats=[&](int phase){
  U z[10]={};xeStats(z,z+1,z+2,z+3,z+4,z+5,z+6,z+7,z+8,z+9);
  fprintf(stderr,"XE %d",phase);for(U u:z)fprintf(stderr," %llu",u);fprintf(stderr,"\n");
  return z[0]+z[1];
 };
 readStats(0);

 NSError *err=nil;
 fprintf(stderr,"STAGE 40 %llu\n",ticks());
 auto lib=[dev newLibraryWithSource:src options:nil error:&err];
 auto desc=[MTLRenderPipelineDescriptor new];
 desc.vertexFunction=[lib newFunctionWithName:@"vert"];desc.fragmentFunction=[lib newFunctionWithName:@"paint"];
 desc.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA8Unorm;
 fprintf(stderr,"STAGE 44 %llu\n",ticks());
 auto rp=[dev newRenderPipelineStateWithDescriptor:desc error:&err];
 fprintf(stderr,"STAGE 45 %llu\n",ticks());
 auto cp=[dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"sampleRed"] error:&err];
 auto prep=[dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"prepare"] error:&err];
 bool reverse=getenv("KFIRST")!=NULL;
 fprintf(stderr,"KFIRST %d\n",reverse);
 if(!rp||!cp||!prep){NSLog(@"%@",err);return 4;}
 std::vector<Data> r(n);
 Data *data=r.data();
 for(int idx=0;idx<4;idx++)barrier[idx]=dispatch_semaphore_create(0);auto group=dispatch_group_create();
 auto second=dispatch_semaphore_create(0);auto go=dispatch_semaphore_create(0);
 auto ready=dispatch_semaphore_create(0);
 fprintf(stderr,"STAGE 52 %llu\n",ticks());
 usleep(140000);fprintf(stderr,"STAGE 152 %llu\n",ticks());
 for(int j=0;j<n;j++){
 fprintf(stderr,"STAGE 53 %llu\n",ticks());
  auto q=[dev newCommandQueue];
 fprintf(stderr,"STAGE 54 %llu\n",ticks());
  auto h=[dev newBufferWithLength:(count+1)*sizeof(uint32_t) options:MTLResourceStorageModeShared];
  auto td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:128 height:128 mipmapped:NO];
  td.usage=MTLTextureUsageShaderRead|MTLTextureUsageRenderTarget;td.storageMode=MTLStorageModePrivate;
 fprintf(stderr,"STAGE 57 %llu\n",ticks());
  auto image=[dev newTextureWithDescriptor:td];
 fprintf(stderr,"STAGE 58 %llu\n",ticks());
  if(!q||!h||!image||(image.heap!=nil)!=(getenv("V9MTL_RESOLVE_HEAP")!=NULL))return 5;
  unsigned *history=(unsigned*)h.contents;
  history[0]=0xdeadbeef;
  std::fill(history+1,history+count+1,0xdeadbeef);
  dispatch_group_async(group,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
   Data &result=data[j];result.commits.reserve(2*count);result.timeline.resize(count);
   dispatch_semaphore_signal(ready);
   dispatch_semaphore_wait(go,DISPATCH_TIME_FOREVER);
  @autoreleasepool{
   id<MTLCommandBuffer> render=[q commandBuffer];
   auto pass=[MTLRenderPassDescriptor renderPassDescriptor];
   pass.colorAttachments[0].texture=image;
   pass.colorAttachments[0].loadAction=MTLLoadActionClear;pass.colorAttachments[0].storeAction=MTLStoreActionStore;
   [[render renderCommandEncoderWithDescriptor:pass] endEncoding];
   id<MTLCommandBuffer> compute=[q commandBuffer];
   auto ce=[compute computeCommandEncoder];
   unsigned seed=17+j*13;
   [ce setComputePipelineState:prep];[ce setBuffer:h offset:0 atIndex:0];[ce setBytes:&seed length:4 atIndex:1];
   [ce dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];[ce endEncoding];
   stage(0,n);
   for(int m=0;m<2;m++){
    bool isCompute=(m==0)==reverse;
    auto cb=isCompute?compute:render;
    [cb addScheduledHandler:^(id<MTLCommandBuffer> b){scheduled[j][m]=ticks();}];
    U t0=ticks();[cb commit];U t1=ticks();[cb waitUntilCompleted];U t2=ticks();
    if(cb.status!=MTLCommandBufferStatusCompleted||cb.error||(isCompute&&history[0]!=seed))abort();
    fprintf(stderr,"CMD %d %d %d %llu %llu %llu %llu %llu %llu %llu %llu\n",j,m,isCompute,t0,t1,(U)(cb.kernelStartTime*1e9),(U)(cb.kernelEndTime*1e9),(U)(cb.GPUStartTime*1e9),(U)(cb.GPUEndTime*1e9),scheduled[j][m].load(),t2);
    stage(m+1,n);
   }
  }
  trace[j][0]=ticks(); const double start=ms();
   for(int k=0;k<count;k++)@autoreleasepool{
    unsigned idx=k;
    id<MTLCommandBuffer> a=nil,b=nil;
    {

    if(k==0)trace[j][1]=ticks();a=[q commandBuffer];
    if(k==0)trace[j][2]=ticks();auto pass=[MTLRenderPassDescriptor renderPassDescriptor];pass.colorAttachments[0].texture=image;
    pass.colorAttachments[0].loadAction=MTLLoadActionDontCare;pass.colorAttachments[0].storeAction=MTLStoreActionStore;
    if(k==0)trace[j][3]=ticks();auto re=[a renderCommandEncoderWithDescriptor:pass];
    if(k==0)trace[j][4]=ticks();[re setRenderPipelineState:rp];[re setFragmentBuffer:h offset:0 atIndex:0];[re setFragmentBytes:&idx length:4 atIndex:1];
    if(k==0)trace[j][5]=ticks();[re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];if(k==0)trace[j][6]=ticks();[re endEncoding];
    }
    if(k==0)trace[j][7]=ticks();auto &x=result.timeline[k];x.a=ticks();[a commit];x.b=ticks();result.commits.push_back((x.b-x.a)*1e-6);

    {
    if(k==0)trace[j][8]=ticks();b=[q commandBuffer];if(k==0)trace[j][9]=ticks();auto ce=[b computeCommandEncoder];
    if(k==0)trace[j][10]=ticks();[ce setComputePipelineState:cp];[ce setTexture:image atIndex:0];[ce setBuffer:h offset:0 atIndex:0];[ce setBytes:&idx length:4 atIndex:1];
    [ce dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];[ce endEncoding];
    }
    if(k==0)trace[j][11]=ticks();x.c=ticks();[b commit];x.d=ticks();result.commits.push_back((x.d-x.c)*1e-6);
    if(k==0)trace[j][12]=ticks();[b waitUntilCompleted];[a waitUntilCompleted];x.done=ticks();x.cs=(U)(b.GPUStartTime*1e9);x.ce=(U)(b.GPUEndTime*1e9);x.gs=(U)(a.GPUStartTime*1e9);x.ge=(U)(a.GPUEndTime*1e9);x.rs=(U)(a.kernelStartTime*1e9);x.re=(U)(a.kernelEndTime*1e9);x.ks=(U)(b.kernelStartTime*1e9);x.ke=(U)(b.kernelEndTime*1e9);
    if(k<3)fprintf(stderr,"KT %d %d %llu %llu %llu %llu\n",j,k,(U)(a.kernelStartTime*1e9),(U)(a.kernelEndTime*1e9),(U)(b.kernelStartTime*1e9),(U)(b.kernelEndTime*1e9));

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
 fprintf(stderr,"STAGE 91 %llu\n",ticks());
 usleep(140000);fprintf(stderr,"STAGE 191 %llu\n",ticks());
 readStats(1);
 double t0=ms();
 for(int i=0;i<n;i++)dispatch_semaphore_signal(go);
 if(dispatch_group_wait(group,dispatch_time(DISPATCH_TIME_NOW,30*NSEC_PER_SEC)))return 7;
 double elapsed=ms()-t0;
 readStats(2);
 for(int j=0;j<n;j++){fprintf(stderr,"TRACE");for(int h=0;h<13;h++)fprintf(stderr," %llu",trace[j][h]);fprintf(stderr,"\n");}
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
 const char *output=getenv("OUTFILE");
 if(!output||!*output)return 18;
 FILE* fp=fopen(output,"wbx");if(!fp)return 18;
 const uint32_t hdr[]={0x31444352,2,sizeof(Sample),(uint32_t)n,(uint32_t)count};
 if(fwrite(hdr,sizeof(hdr),1,fp)!=1)return 19;
 unsigned invalid=0,reversed=0;
 for(auto &part:r)for(auto &x:part.timeline){
  if(!(x.a && x.a<=x.b && x.b<=x.c && x.c<=x.d && x.d<=x.done &&
       x.a<=x.gs && x.gs<=x.ge && x.ge<=x.done && x.c<=x.cs && x.cs<=x.ce && x.ce<=x.done))++invalid;
  else if(x.cs<x.ge)++reversed;
 }
 printf("TIMING invalid=%u compute_start_before_render_end=%u\n",invalid,reversed);
 for(auto &part:r)if(fwrite(part.timeline.data(),sizeof(Sample),count,fp)!=(size_t)count)return 19;
 if(fclose(fp))return 20;
 printf("COUNTS pace=%llu ptmo=%llu over50=%ld ge50=%ld\n",pace,ptmo,lat.end()-std::upper_bound(lat.begin(),lat.end(),50.),lat.end()-std::lower_bound(lat.begin(),lat.end(),50.));
 printf("MIXED queues=%d samples=%d checked=%d errors=%d wrong=%d elapsed_ms=%.3f rate=%.2f p50=%.4f p99=%.4f max=%.4f waits=%llu handoffs=%llu oom=%llu tmo=%llu active=%llu pending=%llu\n",n,n*count,checked,errors,wrong,elapsed,1000.*count*n/elapsed,lat[lat.size()/2],lat[lat.size()*99/100],lat.back(),waits,handoffs,oom,tmo,active,pending);
 U before=readStats(3);
 auto control=[dev newCommandQueue];
 auto dest=[dev newBufferWithLength:4096 options:MTLResourceStorageModeShared];
 if(!control||!dest)return 53;
 memset(dest.contents,0xf1,4096);
 auto verify=[control commandBuffer];auto bl=[verify blitCommandEncoder];
 for(int step=0;step<8;++step)[bl fillBuffer:dest range:NSMakeRange(step*512,512) value:0];
 [bl endEncoding];[verify commit];[verify waitUntilCompleted];
 if(verify.error||verify.status!=MTLCommandBufferStatusCompleted)return 54;
 for(int j=0;j<4096;++j)if(((uint8_t*)dest.contents)[j])return 55;
 if(readStats(4)<before+8)return 56;
 return (invalid||reversed||ptmo||errors||wrong||tmo||oom||active||pending||checked!=2*n*count||handoffs!=checked+2*n||waits==0)?11:0;
}}
