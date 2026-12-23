
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <assert.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdint.h>

typedef void (*DepthStatsFn)(uint64_t *, uint64_t *, int *, int *);
typedef void (*InitStatsFn)(uint64_t *, uint64_t *, uint64_t *);

int main(void) {
    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) { fprintf(stderr, "NO_MTL_DEVICE\n"); return 2; }
        id<MTLCommandQueue> q = [dev newCommandQueue];
        assert(q);

        MTLTextureDescriptor *msaaD = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:64 height:64 mipmapped:NO];
        msaaD.textureType = MTLTextureType2DMultisample;
        msaaD.sampleCount = 4;
        msaaD.storageMode = MTLStorageModePrivate;
        msaaD.usage = MTLTextureUsageRenderTarget;
        id<MTLTexture> msaaTex = [dev newTextureWithDescriptor:msaaD];

        MTLTextureDescriptor *resD = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:64 height:64 mipmapped:NO];
        resD.storageMode = MTLStorageModePrivate;
        resD.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
        id<MTLTexture> resTex = [dev newTextureWithDescriptor:resD];

        MTLTextureDescriptor *dsD = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatDepth32Float_Stencil8 width:64 height:64 mipmapped:NO];
        dsD.textureType = MTLTextureType2DMultisample;
        dsD.sampleCount = 4;
        dsD.storageMode = MTLStorageModePrivate;
        dsD.usage = MTLTextureUsageRenderTarget;
        id<MTLTexture> dsTex = [dev newTextureWithDescriptor:dsD];

        // Also test oddxodd v9clearfix path (33x19)
        MTLTextureDescriptor *oddD = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:33 height:19 mipmapped:NO];
        oddD.storageMode = MTLStorageModePrivate;
        oddD.usage = MTLTextureUsageRenderTarget;
        id<MTLTexture> oddTex = [dev newTextureWithDescriptor:oddD];
        id<MTLBuffer> oddRb = [dev newBufferWithLength:33 * 19 * 4 options:MTLResourceStorageModeShared];

        id<MTLBuffer> readback = [dev newBufferWithLength:64 * 64 * 4 options:MTLResourceStorageModeShared];
        assert(msaaTex && resTex && dsTex && oddTex && oddRb && readback);

        NSError *err = nil;
        NSString *src = @"#include <metal_stdlib>\nusing namespace metal;\n"
                        @"kernel void k(device uint *out [[buffer(0)]], uint id [[thread_position_in_grid]]) { out[id] = 0x11223344u + id; }\n";
        id<MTLLibrary> lib = [dev newLibraryWithSource:src options:nil error:&err];
        assert(lib && !err);
        id<MTLFunction> fn = [lib newFunctionWithName:@"k"];
        id<MTLComputePipelineState> cps = [dev newComputePipelineStateWithFunction:fn error:&err];
        assert(cps && !err);
        id<MTLBuffer> cbuf = [dev newBufferWithLength:256 * 4 options:MTLResourceStorageModeShared];

        for (int iter = 0; iter < 8; iter++) {
            id<MTLCommandBuffer> cb = [q commandBuffer];
            MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
            rp.colorAttachments[0].texture = msaaTex;
            rp.colorAttachments[0].resolveTexture = resTex;
            rp.colorAttachments[0].loadAction = MTLLoadActionClear;
            rp.colorAttachments[0].storeAction = MTLStoreActionMultisampleResolve;
            rp.colorAttachments[0].clearColor = MTLClearColorMake(0.0, 1.0, 0.0, 1.0);
            rp.depthAttachment.texture = dsTex;
            rp.depthAttachment.loadAction = MTLLoadActionClear;
            rp.depthAttachment.storeAction = MTLStoreActionDontCare;
            rp.depthAttachment.clearDepth = 1.0;
            rp.stencilAttachment.texture = dsTex;
            rp.stencilAttachment.loadAction = MTLLoadActionClear;
            rp.stencilAttachment.storeAction = MTLStoreActionDontCare;
            rp.stencilAttachment.clearStencil = 0;

            id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
            assert(re);
            [re endEncoding];

            // Oddxodd clear verification
            MTLRenderPassDescriptor *rpOdd = [MTLRenderPassDescriptor renderPassDescriptor];
            rpOdd.colorAttachments[0].texture = oddTex;
            rpOdd.colorAttachments[0].loadAction = MTLLoadActionClear;
            rpOdd.colorAttachments[0].storeAction = MTLStoreActionStore;
            rpOdd.colorAttachments[0].clearColor = MTLClearColorMake(1.0, 0.0, 0.0, 1.0);
            id<MTLRenderCommandEncoder> re2 = [cb renderCommandEncoderWithDescriptor:rpOdd];
            assert(re2);
            [re2 endEncoding];

            id<MTLComputeCommandEncoder> ce = [cb computeCommandEncoder];
            assert(ce);
            [ce setComputePipelineState:cps];
            [ce setBuffer:cbuf offset:0 atIndex:0];
            [ce dispatchThreads:MTLSizeMake(256, 1, 1) threadsPerThreadgroup:MTLSizeMake(64, 1, 1)];
            [ce endEncoding];

            id<MTLBlitCommandEncoder> be = [cb blitCommandEncoder];
            [be copyFromTexture:resTex sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0)
                     sourceSize:MTLSizeMake(64,64,1) toBuffer:readback destinationOffset:0
             destinationBytesPerRow:64*4 destinationBytesPerImage:64*64*4];
            [be copyFromTexture:oddTex sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0)
                     sourceSize:MTLSizeMake(33,19,1) toBuffer:oddRb destinationOffset:0
             destinationBytesPerRow:33*4 destinationBytesPerImage:33*19*4];
            [be endEncoding];

            [cb commit];
            [cb waitUntilCompleted];
            assert(cb.status == MTLCommandBufferStatusCompleted && !cb.error);

            const uint32_t *px = (const uint32_t *)readback.contents;
            for (int i = 0; i < 64 * 64; i++) assert(px[i] == 0xff00ff00u);
            const uint32_t *opx = (const uint32_t *)oddRb.contents;
            for (int i = 0; i < 33 * 19; i++) assert(opx[i] == 0xffff0000u);
            const uint32_t *co = (const uint32_t *)cbuf.contents;
            for (uint32_t i = 0; i < 256; i++) assert(co[i] == 0x11223344u + i);
        }

        DepthStatsFn dstats = (DepthStatsFn)dlsym(RTLD_DEFAULT, "v9depthfix_get_stats");
        InitStatsFn istats = (InitStatsFn)dlsym(RTLD_DEFAULT, "v9mtlinitfix_get_stats");
        uint64_t layouts = 0, states = 0, drains = 0, waits = 0, throt = 0;
        int inst = 0, gfail = 0;
        if (dstats) dstats(&layouts, &states, &inst, &gfail);
        if (istats) istats(&drains, &waits, &throt);
        assert(inst == 1 && gfail == 0);
        printf("METAL_SMOKE_PASS dev=%s depth_installed=%d guard_failed=%d layouts=%llu states=%llu drains=%llu odd33x19=ok\n",
               dev.name.UTF8String, inst, gfail, layouts, states, drains);
        [cbuf release]; [cps release]; [fn release]; [lib release];
        [oddRb release]; [oddTex release]; [readback release]; [dsTex release]; [resTex release]; [msaaTex release]; [q release]; [dev release];
    }
    return 0;
}
