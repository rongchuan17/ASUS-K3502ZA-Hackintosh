"""Build unmodified suite and instrumented per-queue A/B. Run with python3 build.py <new temporary directory>."""
from pathlib import Path
import subprocess,sys
t,=(Path(__file__).resolve().parents[2]/'07-增量诊断').glob('20261211-1425*/v19_full_stress.mm')
dst=Path(sys.argv[1])
dst.mkdir(exist_ok=True)
def build(src,name):
    cmd=['clang++','-O2','-std=c++17','-fobjc-arc','-Wno-deprecated-declarations',str(src),'-o',str(dst/name)]
    for f in 'Foundation Metal CoreVideo CoreMedia CoreImage IOSurface VideoToolbox OpenGL CoreGraphics'.split():
        cmd+=['-framework',f]
    subprocess.run(cmd,check=True)
build(t,'suite')
code=t.read_text()
code=code[:code.index('static int runPart2')]+code[code.index('static int runPart2'):code.index('static int runPart3')].replace('runPart2(', 'runPart2(int count, ').replace('i < kQueues','i < count').replace('    double tStart = nowMs();','    struct Sample {double a,b,c,d,e,f;}; std::vector<Sample> samples; samples.reserve(50000); double tStart=nowMs();').replace('            [cb commit];\n            [cb waitUntilCompleted];','''            double b=nowMs(); [cb commit]; double c=nowMs();
            [cb waitUntilCompleted]; double f=nowMs();
            samples.push_back({f0,b,c,cb.GPUStartTime*1000.,cb.GPUEndTime*1000.,f});''').replace('fgLat.push_back(nowMs() - f0);','fgLat.push_back(f - f0);').replace('    std::sort(fgLat',r'''    for (auto z:samples) printf("F,%d,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f\n",count,z.a,z.b,z.c,z.d,z.e,z.f);
    std::sort(fgLat''').replace('PART2_RCS_8Q','PART2_RCS')
code+=r'''
#include <mach-o/dyld.h>
#include <dlfcn.h>
static void libraries(){
 for(uint32_t i=0;i<_dyld_image_count();i++){
  const char *n=_dyld_get_image_name(i);
  if(n && (strstr(n,"/GPUBundles/") || strstr(n,"/xe.bundle/") || strstr(n,"AppleIntelTGL")))printf("IMAGE %s\n",n);
 }
}
static void stats(){
 for(auto symbol:{"v9mtlinitfix_get_tracking_stats","v9hdr10sync_get_tracking_stats"}){
  auto f=(void(*)(uint64_t*,uint64_t*,uint64_t*,uint64_t*))dlsym(RTLD_DEFAULT,symbol);
  if(f){ uint64_t a,b,c,d; f(&a,&b,&c,&d);printf("%s tracked=%llu inflight=%llu oom=%llu timeout=%llu\n",symbol,a,b,c,d);}
  else printf("%s unavailable\n",symbol);
 }
}
static int copies(id<MTLDevice> dev){
 id<MTLCommandQueue> q=[dev newCommandQueue];
 size_t n=4194304;
 id<MTLBuffer> src=[dev newBufferWithLength:n+64 options:MTLResourceStorageModeShared];
 id<MTLBuffer> dst=[dev newBufferWithLength:n+64 options:MTLResourceStorageModeShared];
 if(!q||!src||!dst) return 2;
 for(size_t i=0;i<n+64;i++) ((uint8_t*)src.contents)[i]=(uint8_t)(i*137+i/181);
 for(int r=0;r<34;r++)for(int k=0;k<2;k++)@autoreleasepool {
  size_t offset=((r+k)%2)*4;
  memset(dst.contents,0,n);
  double t0=nowMs();id<MTLCommandBuffer> cb=[q commandBuffer];
  id<MTLBlitCommandEncoder> enc=[cb blitCommandEncoder];
  [enc copyFromBuffer:src sourceOffset:offset toBuffer:dst destinationOffset:0 size:n];
  [enc endEncoding];[cb commit]; [cb waitUntilCompleted];double t1=nowMs();
  int err=(cb.status!=MTLCommandBufferStatusCompleted)||memcmp(dst.contents,((uint8_t*)src.contents)+offset,n);
  printf("C,%d,%zu,%.6f,%.6f,%d\n",r,offset,t1-t0,(cb.GPUEndTime-cb.GPUStartTime)*1000.,err);
  if(err)return 1;
 }
 return 0;
}
int main(){@autoreleasepool{
 id<MTLDevice> dev=MTLCreateSystemDefaultDevice();
 if(!dev)return 2; NSError *err=nil;
 id<MTLLibrary> lib=[dev newLibraryWithSource:kShaderSrc options:nil error:&err];
 if(!lib)return 3;
 if(copies(dev))return 4;
 libraries();stats();fflush(stdout);
 for(int n:{1,4,8,8,4,1})@autoreleasepool{
  printf("ROUND %d\n",n);
  if(runPart2(n,dev,lib,4.0))return 5;
  stats();fflush(stdout);
 }
 return 0;
}}
'''
assert 'samples.push_back' in code
f=dst/'lanes.mm'
f.write_text(code)
build(f,'lanes')
# Read counters of the two libraries only when already loaded by the benchmark itself.
monitor=r'''
#include <dlfcn.h>
static void audit_stats(int step){
 for(const char *base:{"v9mtlinitfix","v9hdr10sync"}){
  char path[256],symbol[128]; snprintf(path,sizeof(path),"/Library/GPUBundles/V9AV1/lib%s.dylib",base);
  snprintf(symbol,sizeof(symbol),"%s_get_tracking_stats",base);
  void *h=dlopen(path,RTLD_LAZY|RTLD_NOLOAD);
  auto f=h?(void(*)(uint64_t*,uint64_t*,uint64_t*,uint64_t*))dlsym(h,symbol):nullptr;
  if(f){ uint64_t a,b,c,d; f(&a,&b,&c,&d);printf("step=%d %s tracked=%llu inflight=%llu oom=%llu timeout=%llu\n",step,symbol,a,b,c,d);}
  else printf("step=%d %s unavailable\n",step,symbol);
  if(h)dlclose(h);
 }
}
'''
import re
code=t.read_text().replace('int main(int argc',monitor+'\nint main(int argc')
code=re.sub(r'(rc \|= runPart(\d)\(.*?\);)',r'\1 audit_stats(\2);',code)
f=dst/'tracked.mm'
f.write_text(code)
build(f,'tracked')
