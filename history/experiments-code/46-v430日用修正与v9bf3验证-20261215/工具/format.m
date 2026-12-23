#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <assert.h>
static id<MTLTexture> tex(id<MTLDevice>d, MTLTextureDescriptor *td, int heap) {
    if(!heap)return [d newTextureWithDescriptor:td];
    MTLSizeAndAlign sa=[d heapTextureSizeAndAlignWithDescriptor:td];
    MTLHeapDescriptor *hd=[MTLHeapDescriptor new];
    hd.storageMode=td.storageMode;hd.hazardTrackingMode=MTLHazardTrackingModeTracked;
    hd.size=heap==1?sa.size:((sa.size+0xffff)&~(NSUInteger)0xffff);
    id<MTLHeap> h=[d newHeapWithDescriptor:hd];
    return [h newTextureWithDescriptor:td];
}
int main(void) { @autoreleasepool {
    id<MTLDevice> d=MTLCreateSystemDefaultDevice();
    assert(d && [d supportsTextureSampleCount:4]);
    id<MTLCommandQueue> q=[d newCommandQueue];

    int sizes[]={13,32,48,64,128,256,512};
    for(int bgra=0;bgra<=1;bgra++)
    for(int n=0;n<7;n++)for(int mode=0;mode<=2;mode++)@autoreleasepool{
    int w=sizes[n],pitch=(w*4+255)&~255,sz=pitch*w;
    MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:bgra?MTLPixelFormatBGRA8Unorm:MTLPixelFormatRGBA8Unorm width:w height:w mipmapped:NO];
    td.storageMode=MTLStorageModePrivate;
    td.usage=MTLTextureUsageRenderTarget;
    id<MTLTexture> one=tex(d,td,mode);
    td.textureType=MTLTextureType2DMultisample;
    td.sampleCount=4;
    id<MTLTexture> multi=tex(d,td,0);
    id<MTLBuffer> buf=[d newBufferWithLength:sz options:MTLResourceStorageModeShared];
    assert(q&&one&&multi&&buf);
    int total=0;
    for(int i=0;i<6;i++) {
        int wrong=0;
        id<MTLCommandBuffer> cb=[q commandBuffer];
        MTLRenderPassDescriptor *r=[MTLRenderPassDescriptor renderPassDescriptor];
        BOOL resolve=i%3!=0;
        r.colorAttachments[0].texture=resolve?multi:one;
        r.colorAttachments[0].resolveTexture=resolve?one:nil;
        r.colorAttachments[0].loadAction=MTLLoadActionClear;
        r.colorAttachments[0].storeAction=resolve?MTLStoreActionMultisampleResolve:MTLStoreActionStore;
        r.colorAttachments[0].clearColor=MTLClearColorMake(i%2,1-(i%2),0,1);
        id<MTLRenderCommandEncoder> enc=[cb renderCommandEncoderWithDescriptor:r];
        assert(enc);[enc endEncoding];
        id<MTLBlitCommandEncoder> be=[cb blitCommandEncoder];
        assert(be);
        [be copyFromTexture:one sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(w,w,1) toBuffer:buf destinationOffset:0 destinationBytesPerRow:pitch destinationBytesPerImage:sz];
        [be endEncoding];[cb commit];[cb waitUntilCompleted];
        assert(!cb.error && cb.status==MTLCommandBufferStatusCompleted);
        for(int y=0;y<w;y++)for(int x=0;x<w;x++){
            unsigned char *p=(unsigned char*)buf.contents+y*pitch+x*4;
            if (!(p[bgra?2:0]==255*(i%2) && p[1]==255*(1-i%2) && !p[bgra?0:2] && p[3]==255)) wrong++;
        }
        unsigned char *v=buf.contents;
        printf("frame=%d sample=%d wrong=%d first=%d,%d,%d,%d\n",i,resolve?4:1,wrong,v[0],v[1],v[2],v[3]);
        total+=wrong;
    }
    printf("bgra=%d width=%d mode=%d wrong=%d allocated=%lu heap=%lu\n",bgra,w,mode,total,one.allocatedSize,one.heap.size);
    }
    return 0;
}}
