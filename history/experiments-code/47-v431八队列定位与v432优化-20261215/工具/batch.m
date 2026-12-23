#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <assert.h>
int main(){@autoreleasepool{
    id<MTLDevice>d=MTLCreateSystemDefaultDevice();
    id<MTLCommandQueue>q=[d newCommandQueue];
    assert(q);
    int widths[]={13,32,64,128,256,320,512};
    int total=0,bad=0,sub=0;
    for(int b=0;b<2;b++)for(int n=0;n<7;n++)@autoreleasepool{
        int w=widths[n],h=w==320?180:w,pitch=(w*4+255)&~255,sz=pitch*h;
        MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:b?MTLPixelFormatBGRA8Unorm:MTLPixelFormatRGBA8Unorm width:w height:h mipmapped:NO];
        td.storageMode=MTLStorageModePrivate;td.usage=MTLTextureUsageRenderTarget|MTLTextureUsageShaderRead;
        id<MTLTexture> one[12]={nil};
        for(int j=0;j<12;j++){
            one[j]=[d newTextureWithDescriptor:td];
            assert(one[j].heap && one[j].heap.hazardTrackingMode==MTLHazardTrackingModeTracked);
            if(one[j].heapOffset)sub++;
        }
        td.textureType=MTLTextureType2DMultisample;td.sampleCount=4;
        id<MTLTexture> multi=[d newTextureWithDescriptor:td];
        id<MTLBuffer> buf=[d newBufferWithLength:sz*12 options:MTLResourceStorageModeShared];
        assert(multi&&buf);
        for(int round=0;round<2;round++){
            id<MTLCommandBuffer> cb=[q commandBuffer];
            for(int j=0;j<12;j++){
                if(round&&j%2)continue;
                MTLRenderPassDescriptor *r=[MTLRenderPassDescriptor renderPassDescriptor];
                r.colorAttachments[0].texture=multi;
                r.colorAttachments[0].resolveTexture=one[j];
                r.colorAttachments[0].loadAction=MTLLoadActionClear;
                r.colorAttachments[0].storeAction=MTLStoreActionMultisampleResolve;
                r.colorAttachments[0].clearColor=MTLClearColorMake((j*17+round)/255.,(255-j*9)/255.,round,1);
                id<MTLRenderCommandEncoder> e=[cb renderCommandEncoderWithDescriptor:r];assert(e);[e endEncoding];
            }
            id<MTLBlitCommandEncoder> be=[cb blitCommandEncoder];assert(be);
            for(int j=0;j<12;j++)[be copyFromTexture:one[j] sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(w,h,1) toBuffer:buf destinationOffset:j*sz destinationBytesPerRow:pitch destinationBytesPerImage:sz];
            [be endEncoding];[cb commit];[cb waitUntilCompleted];
            assert(!cb.error&&cb.status==MTLCommandBufferStatusCompleted);
            for(int j=0;j<12;j++){
                int wrong=0,a=round&&!(j%2);
                for(int y=0;y<h;y++)for(int x=0;x<w;x++){
                    unsigned char*p=(unsigned char*)buf.contents+sz*j+pitch*y+x*4;
                    wrong+=p[b?2:0]!=j*17+a||p[1]!=255-j*9||p[b?0:2]!=a*255||p[3]!=255;
                }
                printf("b=%d w=%d round=%d j=%d offset=%lu wrong=%d\n",b,w,round,j,one[j].heapOffset,wrong);
                total+=w*h;bad+=wrong;
            }
        }
    }
    printf("BATCH pixels=%d wrong=%d nonzero_offsets=%d\n",total,bad,sub);
    return bad?13:0;
}}
