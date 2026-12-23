#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <assert.h>
#include <time.h>
int main(void){@autoreleasepool{
    id<MTLDevice> d=MTLCreateSystemDefaultDevice();
    assert(d);
    id<MTLCommandQueue> q=[d newCommandQueue];
    assert(q);
    BOOL on=getenv("V9MTL_RESOLVE_HEAP")!=NULL;
    for(int w=32;w<=256;w*=8){
        MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:w height:w mipmapped:NO];
        td.storageMode=MTLStorageModePrivate;td.usage=MTLTextureUsageRenderTarget|MTLTextureUsageShaderRead;
        for(int i=0;i<6;i++){
            long before=d.currentAllocatedSize,delta=0;
            uint64_t ns=0;
            @autoreleasepool{
                NSMutableArray *arr=[NSMutableArray new];
                uint64_t start=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
                for(int j=0;j<64;j++){
                    id<MTLTexture> t=[d newTextureWithDescriptor:td];
                    assert(t && (t.heap!=nil)==on);
                    [arr addObject:t];
                }
                ns=clock_gettime_nsec_np(CLOCK_UPTIME_RAW)-start;
                delta=(long)d.currentAllocatedSize-before;
                assert(arr.count==64);
            }
            printf("alloc on=%d w=%d round=%d ns_each=%llu delta=%ld after=%ld\n",on,w,i,ns/64,delta,(long)d.currentAllocatedSize-before);
        }
    }
    return 0;
}}
