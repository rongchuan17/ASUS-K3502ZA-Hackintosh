#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
static double nowMs(void){return CACurrentMediaTime()*1000.;}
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
int main(){@autoreleasepool{ return copies(MTLCreateSystemDefaultDevice()); }}
