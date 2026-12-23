#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <assert.h>
int main(void) { @autoreleasepool {
    id<MTLDevice> d=MTLCreateSystemDefaultDevice();
    assert(d && [d supportsTextureSampleCount:4]);
    id<MTLCommandQueue> q=[d newCommandQueue];
    MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:32 height:32 mipmapped:NO];
    td.storageMode=MTLStorageModePrivate;
    td.usage=MTLTextureUsageRenderTarget;
    id<MTLTexture> one=[d newTextureWithDescriptor:td];
    td.textureType=MTLTextureType2DMultisample;
    td.sampleCount=4;
    id<MTLTexture> multi=[d newTextureWithDescriptor:td];
    id<MTLBuffer> buf=[d newBufferWithLength:8192 options:MTLResourceStorageModeShared];
    assert(q&&one&&multi&&buf);
    int total=0;
    for(int i=0;i<12;i++) {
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
        [be copyFromTexture:one sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(32,32,1) toBuffer:buf destinationOffset:0 destinationBytesPerRow:256 destinationBytesPerImage:8192];
        [be endEncoding];[cb commit];[cb waitUntilCompleted];
        assert(!cb.error && cb.status==MTLCommandBufferStatusCompleted);
        for(int y=0;y<32;y++)for(int x=0;x<32;x++){
            unsigned char *p=(unsigned char*)buf.contents+y*256+x*4;
            if (!(p[0]==255*(i%2) && p[1]==255*(1-i%2) && !p[2] && p[3]==255)) wrong++;
        }
        unsigned char *v=buf.contents;
        printf("frame=%d sample=%d wrong=%d first=%d,%d,%d,%d\n",i,resolve?4:1,wrong,v[0],v[1],v[2],v[3]);
        total+=wrong;
    }
    if(total)return 13;
    puts("PASS 4 single + 8 MSAA4 resolves, checked=12288");
    return 0;
}}
