#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <assert.h>
int main(int argc, char **argv) { @autoreleasepool {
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
    NSError *error=nil;
    NSString *src=@"#include <metal_stdlib>\nusing namespace metal; vertex float4 v(uint i [[vertex_id]]){return float4(i==1?3.0:-1.0,i==2?3.0:-1.0,0,1);} fragment float4 f(constant float4 &c [[buffer(0)]]){return c;}";
    id<MTLLibrary> lib=[d newLibraryWithSource:src options:nil error:&error];
    MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];
    pd.vertexFunction=[lib newFunctionWithName:@"v"];
    pd.fragmentFunction=[lib newFunctionWithName:@"f"];
    pd.rasterSampleCount=4;
    pd.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA8Unorm;
    id<MTLRenderPipelineState> ps=[d newRenderPipelineStateWithDescriptor:pd error:&error];
    if(!ps){NSLog(@"%@", error);return 3;}
    for(int mode=0;mode<=6;mode++){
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
        float color[]={i%2,1-i%2,0,1};
        if(resolve && mode==1)r.colorAttachments[0].storeAction=MTLStoreActionStoreAndMultisampleResolve;
        if(resolve && (mode==2||mode==3)){
            MTLRenderPassDescriptor *pre=[r copy];
            pre.colorAttachments[0].storeAction=MTLStoreActionStore;
            pre.colorAttachments[0].resolveTexture=nil;
            if(mode==3)pre.colorAttachments[0].loadAction=MTLLoadActionDontCare;
            id<MTLRenderCommandEncoder> e=[cb renderCommandEncoderWithDescriptor:pre];
            if(mode==3){
                [e setRenderPipelineState:ps];
                [e setFragmentBytes:color length:16 atIndex:0];
                [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
            }
            [e endEncoding];
            r.colorAttachments[0].loadAction=MTLLoadActionLoad;
        }
        if(resolve && mode==5)r.colorAttachments[0].loadAction=MTLLoadActionDontCare;
        id<MTLRenderCommandEncoder> enc=[cb renderCommandEncoderWithDescriptor:r];
        assert(enc);
        if(resolve && (mode==4||mode==5)){
            [enc setRenderPipelineState:ps];
            [enc setFragmentBytes:color length:16 atIndex:0];
            [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        }
        [enc endEncoding];
        if(mode==6){
            [cb commit];[cb waitUntilCompleted];assert(!cb.error);
            cb=[q commandBuffer];
        }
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
    printf("mode=%d wrong=%d\n",mode,total);
    }
    return 0;

    return 0;
}}
