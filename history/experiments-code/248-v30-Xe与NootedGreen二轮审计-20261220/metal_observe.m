#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/message.h>
#import <objc/runtime.h>
#import <os/lock.h>
#define LOG(...) ((void)0)
static int g_xe_verbose;
#include "pattern.inc"
static __weak id observed;
static int copies;
static void observe(id enc,SEL cmd,id src,NSUInteger so,id dst,NSUInteger off,NSUInteger len) {
    if(!copies++)observed=src;
    [(id<MTLBlitCommandEncoder>)enc copyFromBuffer:src sourceOffset:so toBuffer:dst destinationOffset:off size:len];
}
int main(int argc,char **argv){@autoreleasepool{
    id<MTLDevice> d=MTLCreateSystemDefaultDevice();
    if(!d)return 2;
    id<MTLCommandQueue> q=[d newCommandQueue];
    id<MTLBuffer> b=[d newBufferWithLength:4096 options:MTLResourceStorageModeShared];
    id<MTLCommandBuffer> cb=argc>1?[q commandBufferWithUnretainedReferences]:[q commandBuffer];
    id<MTLBlitCommandEncoder> e=[cb blitCommandEncoder];
    g_igblit=objc_getClass("MTLIGAccelBlitCommandEncoder");
    g_sel_commandBuffer=sel_registerName("commandBuffer");
    if(!e||!b||!xe_is_igblit(e)||![e respondsToSelector:g_sel_commandBuffer])return 3;
    g_b2b=(IMP)observe;
    printf("encoder=%s retained=%d\n",object_getClassName(e),cb.retainedReferences);
    for(int i=1;i<=34;i++){
        @autoreleasepool {w_fill(e,NULL,b,NSMakeRange(0,1024),MIN(i,33));}
        if(i>=32)@autoreleasepool{
            printf("n=%d copies=%d evicts=%llu first_source_alive=%d status=%lu\n",i,copies,g_stat_pat_evicts,observed!=nil,(unsigned long)cb.status);
        }
    }
    [e endEncoding];
    printf("ended first_source_alive=%d status=%lu no_commit\n",observed!=nil,(unsigned long)cb.status);
    [b autorelease];[q autorelease];[d autorelease];
    return copies!=34;
}}
