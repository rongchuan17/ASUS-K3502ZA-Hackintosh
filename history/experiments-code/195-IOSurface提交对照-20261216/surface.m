#import <Metal/Metal.h>
#import <IOSurface/IOSurface.h>
#import <Foundation/Foundation.h>
#include <assert.h>
#include <time.h>
#include <unistd.h>
static uint64_t stamp(void){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
enum {width=512, rounds=12};
static IOSurfaceRef createSurface(void){
 IOSurfaceRef s=IOSurfaceCreate((__bridge CFDictionaryRef)@{
  (id)kIOSurfaceWidth:@(width),(id)kIOSurfaceHeight:@(width),
  (id)kIOSurfaceBytesPerElement:@4,(id)kIOSurfacePixelFormat:@(0x42475241u)});
 assert(s&&IOSurfaceGetBytesPerRow(s)==width*4);
 assert(!IOSurfaceLock(s,0,NULL));memset(IOSurfaceGetBaseAddress(s),0x55,width*width*4);
 assert(!IOSurfaceUnlock(s,0,NULL));return s;
}
static void verify(IOSurfaceRef s,unsigned red){
 assert(!IOSurfaceLock(s,kIOSurfaceLockReadOnly,NULL));
 const uint32_t *v=IOSurfaceGetBaseAddress(s);
 uint32_t expect=0xff000000u|(red<<16);
 for(int j=0;j<width*width;j++)assert(v[j]==expect);
 assert(!IOSurfaceUnlock(s,kIOSurfaceLockReadOnly,NULL));
}
int main(void){@autoreleasepool{
 id<MTLDevice>d=MTLCreateSystemDefaultDevice();id<MTLCommandQueue>q=[d newCommandQueue];assert(q);
 MTLTextureDescriptor *desc=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:width height:width mipmapped:NO];
 desc.storageMode=MTLStorageModeShared;desc.usage=MTLTextureUsageRenderTarget;
 IOSurfaceRef shared=createSurface(),fresh[rounds];
 for(int j=0;j<rounds;j++)fresh[j]=createSurface();
 id<MTLTexture> cached=[d newTextureWithDescriptor:desc iosurface:shared plane:0];assert(cached);
 const int order[6][3]={{0,1,2},{2,1,0},{1,2,0},{0,2,1},{2,0,1},{1,0,2}};
 for(int i=-1;i<3*rounds;i++)@autoreleasepool{
  int r=i<0?-1:i/3,mode=i<0?0:order[r%6][i%3];
  IOSurfaceRef s=mode==2?fresh[r]:shared;
  unsigned red=17+i;
  uint64_t a=stamp();
  id<MTLTexture> tex=mode?[d newTextureWithDescriptor:desc iosurface:s plane:0]:cached;
  uint64_t b=stamp();
  assert(tex&&tex.iosurface==s);
  id<MTLCommandBuffer> cb=[q commandBuffer];
  MTLRenderPassDescriptor *pass=[MTLRenderPassDescriptor renderPassDescriptor];
  pass.colorAttachments[0].texture=tex;
  pass.colorAttachments[0].loadAction=MTLLoadActionClear;
  pass.colorAttachments[0].storeAction=MTLStoreActionStore;
  pass.colorAttachments[0].clearColor=MTLClearColorMake(red/255.,0,0,1);
  [[cb renderCommandEncoderWithDescriptor:pass] endEncoding];
  uint64_t c=stamp();[cb commit];uint64_t e=stamp();[cb waitUntilCompleted];uint64_t f=stamp();
  assert(cb.status==MTLCommandBufferStatusCompleted&&!cb.error);
  verify(s,red);
  printf("%d %d %llu %llu %llu %llu %llu %llu\n",r,mode,b-a,c-b,e-c,f-e,f-a,stamp()-f);fflush(stdout);
  usleep(20000);
 }
 CFRelease(shared);for(int j=0;j<rounds;j++)CFRelease(fresh[j]);
}}
