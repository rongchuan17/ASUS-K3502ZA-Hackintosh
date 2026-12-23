#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <assert.h>
int main(void) { @autoreleasepool {
    id<MTLDevice> d=MTLCreateSystemDefaultDevice();
    assert(d && [d supportsTextureSampleCount:4]);
    id<MTLCommandQueue> q=[d newCommandQueue];

    NSString *src=@"#include <metal_stdlib>\nusing namespace metal; kernel void read1(texture2d<float,access::read> t [[texture(0)]], device uchar4 *o [[buffer(0)]],uint2 i [[thread_position_in_grid]]){o[i.y*64+i.x]=uchar4(round(255*t.read(i)));} kernel void read4(texture2d_ms<float,access::read> t [[texture(0)]], device uchar4 *o [[buffer(0)]],uint2 i [[thread_position_in_grid]]){o[i.y*64+i.x]=uchar4(round(63.75f*(t.read(i,0)+t.read(i,1)+t.read(i,2)+t.read(i,3))));}";
    NSError *err=nil;
    id<MTLLibrary> lib=[d newLibraryWithSource:src options:nil error:&err];
    if(!lib){NSLog(@"%@",err);return 2;}
    id<MTLComputePipelineState> ps1=[d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"read1"] error:&err];
    id<MTLComputePipelineState> ps4=[d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"read4"] error:&err];
    assert(ps1&&ps4);
    for(int mode=0;mode<=10;mode++) {
    MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:32 height:32 mipmapped:NO];
    td.storageMode=MTLStorageModePrivate;
    td.usage=MTLTextureUsageRenderTarget;

    if(mode&1)td.allowGPUOptimizedContents=NO;
    if(mode>=4)td.usage |= MTLTextureUsageShaderRead;
    if(mode==5)td.usage |= MTLTextureUsageShaderWrite;
    if(mode==6)td.storageMode=MTLStorageModeShared;
    if(mode==7)td.usage |= MTLTextureUsagePixelFormatView;
    id<MTLTexture> one=[d newTextureWithDescriptor:td];
    td.textureType=MTLTextureType2DMultisample;

    td.sampleCount=4;
    td.storageMode=MTLStorageModePrivate;
    td.usage=MTLTextureUsageRenderTarget | (mode>=4?MTLTextureUsageShaderRead:0);
    td.allowGPUOptimizedContents=(mode&2)==0;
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

        BOOL avg=resolve && mode>=9;
        if(avg){ r.colorAttachments[0].storeAction=MTLStoreActionStore;r.colorAttachments[0].resolveTexture=nil; }
        id<MTLRenderCommandEncoder> enc=[cb renderCommandEncoderWithDescriptor:r];
        assert(enc);[enc endEncoding];

        if(mode>=8) {
            id<MTLComputeCommandEncoder> co=[cb computeCommandEncoder];
            [co setComputePipelineState:avg?ps4:ps1];
            [co setBuffer:buf offset:0 atIndex:0];
            [co setTexture:avg?multi:one atIndex:0];
            [co dispatchThreadgroups:MTLSizeMake(4,4,1) threadsPerThreadgroup:MTLSizeMake(8,8,1)];
            [co endEncoding];
        }else{
        id<MTLBlitCommandEncoder> be=[cb blitCommandEncoder];
        assert(be);
        [be copyFromTexture:one sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(32,32,1) toBuffer:buf destinationOffset:0 destinationBytesPerRow:256 destinationBytesPerImage:8192];
        [be endEncoding];}[cb commit];[cb waitUntilCompleted];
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
}}
