#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#import <objc/message.h>
#import <os/lock.h>
#include <assert.h>
#include <time.h>
#define LOG(...) ((void)0)
static int g_xe_verbose;
#include INPUT
#include FILL
int main(){@autoreleasepool{
 id<MTLDevice>d=MTLCreateSystemDefaultDevice();assert(d);
 id<MTLCommandQueue> *qs=calloc(8,sizeof(*qs));
 for(int i=0;i<8;i++){qs[i]=[d newCommandQueue];assert(qs[i]);}
 id<MTLCommandBuffer>first=[qs[0] commandBuffer];
 id enc=[first blitCommandEncoder];
 g_igblit=object_getClass(enc);
 g_sel_copyB2B=@selector(copyFromBuffer:sourceOffset:toBuffer:destinationOffset:size:);
 g_b2b=[enc methodForSelector:g_sel_copyB2B];
 assert(g_b2b);[enc endEncoding];[first commit];[first waitUntilCompleted];assert(first.status==MTLCommandBufferStatusCompleted);
 __block int ok=0;
 dispatch_apply(8,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^(size_t j){@autoreleasepool{
  const NSUInteger len=196736;
  id<MTLBuffer>b=[d newBufferWithLength:len options:MTLResourceStorageModeShared];assert(b);
  for(int k=0;k<12;k++){@autoreleasepool{
   NSUInteger sizes[]={4,64,65532,65536,65540,131084};
   NSUInteger off=4*((k+3*j)%16), n=sizes[k%6];
   memset(b.contents,0xa5,len);
   id<MTLCommandBuffer>cb=[qs[j] commandBuffer];id e=[cb blitCommandEncoder];
   assert(xe_fill_as_copy(e,b,NSMakeRange(off,n),0));
   [e endEncoding];[cb commit];[cb waitUntilCompleted];
   assert(cb.status==MTLCommandBufferStatusCompleted && !cb.error);
   const uint8_t*bytes=b.contents;
   for(NSUInteger i=0;i<len;i++)assert(bytes[i]==((off<=i&&i<off+n)?0:0xa5));
   __atomic_fetch_add(&ok,1,__ATOMIC_RELAXED);
  }}
  [b release];
 }});
 assert(ok==96&&g_stat_pat_hits+g_stat_pat_misses==96);
 printf("%s completed=%d hits=%llu misses=%llu\n",INPUT,ok,g_stat_pat_hits,g_stat_pat_misses);
 for(int i=0;i<8;i++)[qs[i] release];free(qs);[d release];
}}
