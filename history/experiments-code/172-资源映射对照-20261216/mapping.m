#import <Metal/Metal.h>
#import <Foundation/Foundation.h>
#include <time.h>
#include <assert.h>
static uint64_t now(void){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);}
int main(void){@autoreleasepool{
 id<MTLDevice>d=MTLCreateSystemDefaultDevice();
 id<MTLCommandQueue>q=[d newCommandQueue];
 id<MTLBuffer>dst=[d newBufferWithLength:4096 options:0];
 assert(q&&dst);
 const int sizes[]={4096,1048576,8388608};
 for(int r=0;r<12;r++)for(int j=0;j<3;j++)@autoreleasepool{
 int size=sizes[(j+r)%3];
 id<MTLBuffer>pool[4];
 for(int i=0;i<4;i++){
  pool[i]=[d newBufferWithLength:size options:0];assert(pool[i]);
  memset(pool[i].contents,1+i,size);
 }
 for(int n=0;n<16;n++)@autoreleasepool{
  int index=n%4;
  id<MTLCommandBuffer>b=[q commandBuffer];
  id<MTLBlitCommandEncoder>be=[b blitCommandEncoder];
  *(uint32_t *)dst.contents=0;
  [be copyFromBuffer:pool[index] sourceOffset:size-4 toBuffer:dst destinationOffset:0 size:4];
  [be endEncoding];
  uint64_t a=now();[b commit];uint64_t c=now();[b waitUntilCompleted];uint64_t t=now();
  assert(b.status==MTLCommandBufferStatusCompleted&&*(uint32_t *)dst.contents==(index+1)*0x01010101U);
  printf("%d %d %d %llu %llu\n",r,size,n,c-a,t-a);
 }
 }
}}
