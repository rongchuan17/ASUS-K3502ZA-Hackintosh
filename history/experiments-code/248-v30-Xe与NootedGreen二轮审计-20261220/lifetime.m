#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <dlfcn.h>
#include <stdio.h>
#include <unistd.h>
typedef void (*Cache)(uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*);
static Cache stats;
static uint64_t report(id<MTLDevice> d,const char *name) {
    uint64_t hits=0,misses=0,inflight=0,calls=0;
    stats(NULL,NULL,NULL,NULL,&hits,&misses,&inflight,NULL,&calls,NULL);
    printf("%s hits=%llu misses=%llu tmp_inflight=%llu calls=%llu device_allocated=%lu\n",name,hits,misses,inflight,calls,(unsigned long)d.currentAllocatedSize);
    return inflight;
}
static int batch(id<MTLCommandQueue> q,id<MTLBuffer> src,id<MTLBuffer> dst,int count,BOOL submit,NSUInteger off){
    int live=0;
    for(int i=0;i<count;i++){
        __weak id weak=nil;
        @autoreleasepool{
            id<MTLCommandBuffer> c=[q commandBuffer];
            if(!c)return -1;
            weak=c;
            id<MTLBlitCommandEncoder> b=[c blitCommandEncoder];
            if(!b)return -2;
            [b copyFromBuffer:src sourceOffset:off toBuffer:dst destinationOffset:off size:4096];
            [b endEncoding];
            if(submit){[c commit];[c waitUntilCompleted];if(c.status!=MTLCommandBufferStatusCompleted)return -3;}
        }
        if(weak)live++;
    }
    printf("batch n=%d submit=%d off=%lu still_alive=%d\n",count,submit,(unsigned long)off,live);
    return live;
}
int main(){@autoreleasepool {
    id<MTLDevice> d=MTLCreateSystemDefaultDevice();
    if(!d){puts("no device");return 2;}
    void *h=dlopen("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib",RTLD_NOLOAD|RTLD_NOW);
    if(!h || !(stats=(Cache)dlsym(h,"xedrv_get_cache_stats"))){puts("missing stats");return 3;}
    id<MTLBuffer> a=[d newBufferWithLength:8192 options:MTLResourceStorageModeShared];
    id<MTLBuffer> b=[d newBufferWithLength:8192 options:MTLResourceStorageModeShared];
    if(!a || !b)return 4;
    id<MTLCommandQueue> q=[d newCommandQueue];
    if(!q)return 5;
    for(int i=0;i<5;i++){
        int rc=batch(q,a,b,i==0||i==4?2:8,i==0||i==4,i==1?4:0);
        if(rc<0)return 6;
        report(d,"after");
    }
    q=nil;
    usleep(100000);
    report(d,"queue released");
    return 0;
}}
