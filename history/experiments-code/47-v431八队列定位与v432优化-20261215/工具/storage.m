#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <assert.h>
#include <time.h>
int main(){@autoreleasepool{
    id<MTLDevice>d=MTLCreateSystemDefaultDevice();
    id<MTLCommandQueue>q=[d newCommandQueue];
    assert(q);
    for(int w=32;w<=256;w*=8)for(int mode=0;mode<5;mode++)@autoreleasepool{
        MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:w height:w mipmapped:NO];
        td.storageMode=MTLStorageModePrivate;td.usage=MTLTextureUsageRenderTarget|MTLTextureUsageShaderRead;
        MTLTextureDescriptor *mt=[td copy];mt.textureType=MTLTextureType2DMultisample;mt.sampleCount=4;
        id<MTLTexture> multi=[d newTextureWithDescriptor:mt];
        MTLSizeAndAlign sa=[d heapTextureSizeAndAlignWithDescriptor:td];
        NSUInteger pitch=(w*4+255)&~255;
        id<MTLBuffer> buf=[d newBufferWithLength:pitch*w options:MTLResourceStorageModeShared];
        MTLHeapDescriptor *hd=[MTLHeapDescriptor new];
        hd.storageMode=MTLStorageModePrivate;hd.hazardTrackingMode=MTLHazardTrackingModeTracked;
        hd.size=sa.size;
        long before=d.currentAllocatedSize;
        id<MTLHeap> heaps[32]={nil};
        if(mode==1)for(int j=0;j<32;j++)heaps[j]=[d newHeapWithDescriptor:hd];
        if(mode==2){hd.size=((sa.size+sa.align-1)/sa.align*sa.align)*32;heaps[0]=[d newHeapWithDescriptor:hd];}
        for(int r=0;r<5;r++)@autoreleasepool{
            NSMutableArray *arr=[NSMutableArray new];
            uint64_t start=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
            for(int j=0;j<32;j++){
                id<MTLTexture> t=nil;
                if(mode==3){
                    id<MTLBuffer> mem=[d newBufferWithLength:pitch*w options:MTLResourceStorageModePrivate];
                    t=[mem newTextureWithDescriptor:td offset:0 bytesPerRow:pitch];
                }else if(mode==4)t=[d newTextureWithDescriptor:td];
                else {
                    id<MTLHeap> h=mode==0?[d newHeapWithDescriptor:hd]:heaps[mode==1?j:0];
                    t=[h newTextureWithDescriptor:td];
                }
                if(!t)break;
                [arr addObject:t];
            }
            uint64_t ns=clock_gettime_nsec_np(CLOCK_UPTIME_RAW)-start;
            int wrong=0;
            long delta=(long)d.currentAllocatedSize-before;
            for(id<MTLTexture> one in arr){
                id<MTLCommandBuffer> cb=[q commandBuffer];
                MTLRenderPassDescriptor *rpd=[MTLRenderPassDescriptor renderPassDescriptor];
                rpd.colorAttachments[0].texture=multi;
                rpd.colorAttachments[0].resolveTexture=one;
                rpd.colorAttachments[0].loadAction=MTLLoadActionClear;
                rpd.colorAttachments[0].storeAction=MTLStoreActionMultisampleResolve;
                rpd.colorAttachments[0].clearColor=MTLClearColorMake(1,0,0,1);
                id<MTLRenderCommandEncoder> e=[cb renderCommandEncoderWithDescriptor:rpd];assert(e);[e endEncoding];
                id<MTLBlitCommandEncoder> be=[cb blitCommandEncoder];assert(be);
                [be copyFromTexture:one sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(w,w,1) toBuffer:buf destinationOffset:0 destinationBytesPerRow:pitch destinationBytesPerImage:pitch*w];
                [be endEncoding];[cb commit];[cb waitUntilCompleted];assert(!cb.error);
                for(int y=0;y<w;y++)for(int x=0;x<w;x++){
                    unsigned char *p=(unsigned char*)buf.contents+y*pitch+x*4;
                    wrong+=p[0]!=255||p[1]||p[2]||p[3]!=255;
                }
                if(r>0)break;
            }
            printf("w=%d mode=%d r=%d size=%lu align=%lu n=%lu ns=%llu delta=%ld wrong=%d\n",w,mode,r,sa.size,sa.align,arr.count,ns/32,delta,wrong);fflush(stdout);
        }
    }
}}
