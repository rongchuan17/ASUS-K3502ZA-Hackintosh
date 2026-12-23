#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <assert.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdint.h>

typedef void (*DepthStatsFn)(uint64_t *, uint64_t *, int *, int *);
typedef void (*InitStatsFn)(uint64_t *, uint64_t *, uint64_t *);
typedef uint32_t (*XeAbiFn)(void);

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

        id<MTLBuffer> readback = [dev newBufferWithLength:64 * 64 * 4 options:MTLResourceStorageModeShared];
        assert(msaaTex && resTex && dsTex && readback);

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
            [be endEncoding];

            [cb commit];
            [cb waitUntilCompleted];
            assert(cb.status == MTLCommandBufferStatusCompleted && !cb.error);

            const uint32_t *px = (const uint32_t *)readback.contents;
            for (int i = 0; i < 64 * 64; i++) assert(px[i] == 0xff00ff00u);
            const uint32_t *co = (const uint32_t *)cbuf.contents;
            for (uint32_t i = 0; i < 256; i++) assert(co[i] == 0x11223344u + i);
        }

        void *hm = dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib", RTLD_NOLOAD | RTLD_LAZY);
        void *hx = dlopen("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib", RTLD_NOLOAD | RTLD_LAZY);
        assert(hm && hx);
        DepthStatsFn dstats = (DepthStatsFn)dlsym(hm, "v9depthfix_get_stats");
        InitStatsFn istats = (InitStatsFn)dlsym(hm, "v9mtlinitfix_get_stats");
        XeAbiFn xabi = (XeAbiFn)dlsym(hx, "xedrv_depth_compat_abi_version");
        assert(dstats && istats && xabi && xabi() == 1u);
        uint64_t layouts = 0, states = 0, drains = 0, waits = 0, throt = 0;
        int inst = 0, gfail = 0;
        dstats(&layouts, &states, &inst, &gfail);
        istats(&drains, &waits, &throt);
        assert(inst == 1 && gfail == 0);
        printf("LIVE_SYSTEM_SMOKE_PASS dev=%s metal_loaded=1 xe_loaded=1 xe_abi=%u depth_installed=%d guard_failed=%d layouts=%llu states=%llu drains=%llu\n",
               dev.name.UTF8String, xabi(), inst, gfail, layouts, states, drains);
        dlclose(hm); dlclose(hx);
        [cbuf release]; [cps release]; [fn release]; [lib release];
        [readback release]; [dsTex release]; [resTex release]; [msaaTex release]; [q release]; [dev release];
    }
    return 0;
}
