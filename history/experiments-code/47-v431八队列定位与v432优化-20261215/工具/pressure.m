#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <assert.h>
#include <unistd.h>
int main(void){@autoreleasepool{
    id<MTLDevice>d=MTLCreateSystemDefaultDevice();
    id<MTLCommandQueue>q=[d newCommandQueue];
    assert(q);
    MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:256 height:256 mipmapped:NO];
    td.storageMode=MTLStorageModePrivate;
    td.usage=MTLTextureUsageRenderTarget|MTLTextureUsageShaderRead;
    long base=d.currentAllocatedSize;
    long last=0;
    for(int r=0;r<4;r++){
        @autoreleasepool{
            NSMutableArray *arr=[NSMutableArray new];
            dispatch_apply(8,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^(size_t j){
                @autoreleasepool{
                    MTLTextureDescriptor *local=[td copy];
                    for(int i=0;i<12;i++){
                        id<MTLTexture>t=[d newTextureWithDescriptor:local];
                        assert(t&&t.heap&&t.heap.size==[d heapTextureSizeAndAlignWithDescriptor:local].size);
                        @synchronized(arr){[arr addObject:t];}
                    }
                }
            });
            assert(arr.count==96);
            NSMutableSet *identities=[NSMutableSet new];
            for(id<MTLTexture> t in arr)[identities addObject:[NSValue valueWithNonretainedObject:t.heap]];
            assert(identities.count==96);
            printf("round=%d active=%ld heaps=%lu\n",r,(long)d.currentAllocatedSize-base,identities.count);
        }
        last=(long)d.currentAllocatedSize-base;
        printf("retained=%ld\n",last);
        assert(last<=18*1024*1024 && last>=0);
    }
    assert(last>0);
    for(int i=0;i<60;i++){
        usleep(100000);
        if((long)d.currentAllocatedSize==base){
            printf("PASS idle_ms=%d remaining=0\n",100*(i+1));return 0;
        }
    }
    printf("FAIL remaining=%ld\n",(long)d.currentAllocatedSize-base);return 11;
}}
