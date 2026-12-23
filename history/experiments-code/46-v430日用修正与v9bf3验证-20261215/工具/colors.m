#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <assert.h>
static id<MTLRenderPipelineState> makePipeline(id<MTLDevice> dev, id<MTLLibrary> lib, MTLPixelFormat fmt, NSUInteger samples){
    MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];
    pd.vertexFunction=[lib newFunctionWithName:@"v"];
    pd.fragmentFunction=[lib newFunctionWithName:@"f"];
    pd.rasterSampleCount=samples;
    pd.colorAttachments[0].pixelFormat=fmt;
    return [dev newRenderPipelineStateWithDescriptor:pd error:NULL];
}
int main(int argc,char **argv){@autoreleasepool{
    id<MTLDevice> d=MTLCreateSystemDefaultDevice();
    id<MTLCommandQueue> q=[d newCommandQueue];
    assert(q&&[d supportsTextureSampleCount:4]);
    BOOL enabled=getenv("V9MTL_RESOLVE_HEAP")!=NULL;
    NSString *src=@"#include <metal_stdlib>\nusing namespace metal; vertex float4 v(uint i [[vertex_id]]){return float4(i==1?3.0:-1.0,i==2?3.0:-1.0,0,1);} fragment float4 f(){return float4(0,0,1,1);}";
    id<MTLLibrary> lib=[d newLibraryWithSource:src options:nil error:NULL];
    assert(lib);
    int widths[]={13,32,48,64,128,256,512,320,640}, heights[]={13,32,48,64,128,256,512,180,360};
    int total=0,checked=0,wrongSingle=0,wrongMulti=0,passCount=0;
    for(int b=0;b<2;b++){
        MTLPixelFormat fmt=b?MTLPixelFormatBGRA8Unorm:MTLPixelFormatRGBA8Unorm;
        id<MTLRenderPipelineState> ps1=makePipeline(d,lib,fmt,1),ps4=makePipeline(d,lib,fmt,4);
        assert(ps1&&ps4);
        for(int n=0;n<9;n++)for(int read=0;read<2;read++)@autoreleasepool{
            int w=widths[n],h=heights[n],pitch=(w*4+255)&~255,sz=pitch*h;
            MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:fmt width:w height:h mipmapped:NO];
            td.storageMode=MTLStorageModePrivate;td.usage=MTLTextureUsageRenderTarget|(read?MTLTextureUsageShaderRead:0);
            id<MTLTexture> one=[d newTextureWithDescriptor:td];
            assert((one.heap!=nil)==enabled);
            if(enabled)assert(one.heap.size==[d heapTextureSizeAndAlignWithDescriptor:td].size && one.heap.hazardTrackingMode==MTLHazardTrackingModeTracked);
            td.textureType=MTLTextureType2DMultisample;td.sampleCount=4;
            id<MTLTexture> multi=[d newTextureWithDescriptor:td];
            id<MTLBuffer> buf=[d newBufferWithLength:sz options:MTLResourceStorageModeShared];
            assert(one&&multi&&!multi.heap&&buf);
            int mismatch=0;
            for(int i=0;i<6;i++)@autoreleasepool{
                BOOL resolve=i%3!=0,draw=i>=3;
                id<MTLCommandBuffer> cb=[q commandBuffer];
                MTLRenderPassDescriptor *r=[MTLRenderPassDescriptor renderPassDescriptor];
                r.colorAttachments[0].texture=resolve?multi:one;
                r.colorAttachments[0].resolveTexture=resolve?one:nil;
                r.colorAttachments[0].loadAction=MTLLoadActionClear;
                r.colorAttachments[0].storeAction=resolve?(i%3==1?MTLStoreActionMultisampleResolve:MTLStoreActionStoreAndMultisampleResolve):MTLStoreActionStore;
                r.colorAttachments[0].clearColor=MTLClearColorMake(i%2,1-i%2,0,1);
                id<MTLRenderCommandEncoder> enc=[cb renderCommandEncoderWithDescriptor:r];
                assert(enc);
                if(draw){
                    [enc setRenderPipelineState:resolve?ps4:ps1];
                    [enc setScissorRect:(MTLScissorRect){1,2,w/2,h/2}];
                    [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                }
                [enc endEncoding];
                id<MTLBlitCommandEncoder> be=[cb blitCommandEncoder];assert(be);
                [be copyFromTexture:one sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(w,h,1) toBuffer:buf destinationOffset:0 destinationBytesPerRow:pitch destinationBytesPerImage:sz];
                [be endEncoding];[cb commit];[cb waitUntilCompleted];
                assert(!cb.error&&cb.status==MTLCommandBufferStatusCompleted);
                int wrong=0;
                for(int y=0;y<h;y++)for(int x=0;x<w;x++){
                    unsigned char *p=(unsigned char*)buf.contents+y*pitch+x*4;
                    BOOL blue=draw&&x>=1&&y>=2&&x<1+w/2&&y<2+h/2;
                    if(p[b?2:0]!=(blue?0:255*(i%2))||p[1]!=(blue?0:255*(1-i%2))||p[b?0:2]!=(blue?255:0)||p[3]!=255)wrong++;
                }
                if(resolve)wrongMulti+=wrong;else wrongSingle+=wrong;
                mismatch+=wrong;checked+=w*h;passCount++;
            }
            printf("bgra=%d w=%d h=%d read=%d wrong=%d allocated=%lu heap=%lu\n",b,w,h,read,mismatch,one.allocatedSize,one.heap.size);
            total+=mismatch;
        }
    }
    for(int i=0;i<6;i++){
        MTLTextureDescriptor *t=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:i==1?MTLPixelFormatRGBA8Unorm_sRGB:MTLPixelFormatRGBA8Unorm width:32 height:32 mipmapped:i==2];
        t.storageMode=i==0?MTLStorageModeShared:MTLStorageModePrivate;
        t.usage=MTLTextureUsageRenderTarget|(i==3?MTLTextureUsageShaderWrite:0);
        if(i==4)t.hazardTrackingMode=MTLHazardTrackingModeUntracked;
        if(i==5)t.allowGPUOptimizedContents=NO;
        id<MTLTexture> x=[d newTextureWithDescriptor:t];assert(x&&!x.heap);
    }
    printf("on=%d frames=%d pixels=%d wrongSingle=%d wrongMulti=%d exclusions=6\n",enabled,passCount,checked,wrongSingle,wrongMulti);
    return total?13:0;
}}
