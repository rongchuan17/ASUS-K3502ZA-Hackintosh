// Fixture-only change: recognize candidate-specific isolation variables.
#import <Foundation/Foundation.h>
#import <IOSurface/IOSurface.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#include <dlfcn.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static uint64_t now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_UPTIME_RAW, &ts);
    return (uint64_t)ts.tv_sec * 1000ull + (uint64_t)ts.tv_nsec / 1000000ull;
}

static const char *kShaderSrc =
    "#include <metal_stdlib>\n"
    "using namespace metal;\n"
    "struct VOut { float4 pos [[position]]; };\n"
    "vertex VOut vs_tri(uint vid [[vertex_id]]) {\n"
    "    float2 p[3] = { float2(-1.0, -1.0), float2(3.0, -1.0), float2(-1.0, 3.0) };\n"
    "    VOut o; o.pos = float4(p[vid], 0.0, 1.0); return o;\n"
    "}\n"
    "fragment float4 fs_heavy_green(float4 pos [[position]], constant int &iters [[buffer(0)]]) {\n"
    "    float acc = 0.0;\n"
    "    for (int i = 0; i < iters; i++)\n"
    "        acc += sin(pos.x * 0.013 + float(i) * 0.17);\n"
    "    float eps = clamp(acc * 1e-6, -0.002, 0.002);\n"
    "    return float4(0.1 + eps, 0.9, 0.2, 1.0);\n"
    "}\n"
    "fragment float4 fs_red() {\n"
    "    return float4(1.0, 0.0, 0.0, 1.0);\n"
    "}\n"
    "fragment float4 fs_green() {\n"
    "    return float4(0.1, 0.9, 0.2, 1.0);\n"
    "}\n"
    "fragment float4 fs_heavy_sample(texture2d<float, access::sample> t [[texture(0)]],\n"
    "                                float4 pos [[position]],\n"
    "                                constant int &iters [[buffer(0)]]) {\n"
    "    constexpr sampler s(filter::nearest);\n"
    "    float acc = 0.0;\n"
    "    for (int i = 0; i < iters; i++)\n"
    "        acc += sin(pos.x * 0.013 + float(i) * 0.17);\n"
    "    float eps = clamp(acc * 1e-6, -0.002, 0.002);\n"
    "    float4 c = t.sample(s, pos.xy / float2(t.get_width(), t.get_height()));\n"
    "    return float4(c.r + eps, c.g, c.b, c.a);\n"
    "}\n"
    "fragment float4 fs_copy(texture2d<float, access::sample> t [[texture(0)]], float4 pos [[position]]) {\n"
    "    constexpr sampler s(filter::nearest);\n"
    "    return t.sample(s, pos.xy / float2(t.get_width(), t.get_height()));\n"
    "}\n"
    "kernel void k_heavy_fill(texture2d<float, access::write> dst [[texture(0)]],\n"
    "                         constant int &iters [[buffer(0)]],\n"
    "                         uint2 gid [[thread_position_in_grid]]) {\n"
    "    if (gid.x < dst.get_width() && gid.y < dst.get_height()) {\n"
    "        float acc = 0.0;\n"
    "        for (int i = 0; i < iters; i++)\n"
    "            acc += sin(float(gid.x + i) * 0.17);\n"
    "        float eps = clamp(acc * 1e-6, -0.002, 0.002);\n"
    "        dst.write(float4(0.1 + eps, 0.9, 0.2, 1.0), gid);\n"
    "    }\n"
    "}\n"
    "kernel void k_read(texture2d<float, access::read> src [[texture(0)]],\n"
    "                   texture2d<float, access::write> dst [[texture(1)]],\n"
    "                   uint2 gid [[thread_position_in_grid]]) {\n"
    "    if (gid.x < dst.get_width() && gid.y < dst.get_height())\n"
    "        dst.write(src.read(gid), gid);\n"
    "}\n";

static id<MTLTexture> make_iosurf_tex(id<MTLDevice> dev, MTLPixelFormat fmt, OSType fourcc,
                                      NSUInteger bpp, NSUInteger w, NSUInteger h,
                                      MTLStorageMode sm, MTLTextureUsage usage) {
    NSDictionary *props = @{
        (id)kIOSurfaceWidth:           @(w),
        (id)kIOSurfaceHeight:          @(h),
        (id)kIOSurfaceBytesPerElement: @(bpp),
        (id)kIOSurfaceBytesPerRow:     @(w * bpp),
        (id)kIOSurfaceAllocSize:       @(w * h * bpp),
        (id)kIOSurfacePixelFormat:     @(fourcc),
    };
    IOSurfaceRef surf = IOSurfaceCreate((__bridge CFDictionaryRef)props);
    if (!surf) return nil;
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:fmt
                                                                                 width:w
                                                                                height:h
                                                                             mipmapped:NO];
    d.storageMode = sm;
    d.usage = usage;
    id<MTLTexture> t = [dev newTextureWithDescriptor:d iosurface:surf plane:0];
    CFRelease(surf);
    return t;
}

static id<MTLTexture> make_priv_tex(id<MTLDevice> dev, NSUInteger w, NSUInteger h) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                 width:w
                                                                                height:h
                                                                             mipmapped:NO];
    d.storageMode = MTLStorageModePrivate;
    d.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
    return [dev newTextureWithDescriptor:d];
}

static int check_green_bgra8(id<MTLDevice> dev, id<MTLCommandQueue> q, id<MTLTexture> tex) {
    NSUInteger w = tex.width, h = tex.height;
    id<MTLBuffer> buf = [dev newBufferWithLength:w * h * 4 options:MTLResourceStorageModeShared];
    id<MTLCommandBuffer> cb = [q commandBuffer];
    id<MTLBlitCommandEncoder> b = [cb blitCommandEncoder];
    [b copyFromTexture:tex sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0)
            sourceSize:MTLSizeMake(w,h,1) toBuffer:buf destinationOffset:0
    destinationBytesPerRow:w*4 destinationBytesPerImage:w*h*4];
    [b endEncoding];
    [cb commit];
    [cb waitUntilCompleted];
    const uint8_t *p = (const uint8_t *)[buf contents];
    int bad = 0;
    for (NSUInteger i = 0; i < w * h; i++) {
        if (abs((int)p[i*4] - 51) > 5 || abs((int)p[i*4+1] - 230) > 5 || abs((int)p[i*4+2] - 26) > 5) {
            bad++;
        }
    }
    return bad;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        BOOL singleQOnly = (argc > 1 && strcmp(argv[1], "--singleq") == 0);
        BOOL compositorEvTest = (argc > 1 && strcmp(argv[1], "--compositor-ev-test") == 0);
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) {
            fprintf(stderr, "ERROR: no Metal device\n");
            return 2;
        }
        id<MTLCommandQueue> q1 = [dev newCommandQueue];
        NSError *err = nil;
        id<MTLLibrary> lib = [dev newLibraryWithSource:[NSString stringWithUTF8String:kShaderSrc] options:nil error:&err];
        if (!lib) {
            fprintf(stderr, "ERROR compiling shaders: %s\n", [[err localizedDescription] UTF8String]);
            return 2;
        }

        id<MTLFunction> fVs = [lib newFunctionWithName:@"vs_tri"];
        MTLRenderPipelineDescriptor *rpd = [MTLRenderPipelineDescriptor new];
        rpd.vertexFunction = fVs;
        rpd.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;

        rpd.fragmentFunction = [lib newFunctionWithName:@"fs_heavy_green"];
        id<MTLRenderPipelineState> pHeavyGreen = [dev newRenderPipelineStateWithDescriptor:rpd error:&err];
        rpd.fragmentFunction = [lib newFunctionWithName:@"fs_red"];
        id<MTLRenderPipelineState> pRed = [dev newRenderPipelineStateWithDescriptor:rpd error:&err];
        rpd.fragmentFunction = [lib newFunctionWithName:@"fs_green"];
        id<MTLRenderPipelineState> pGreen = [dev newRenderPipelineStateWithDescriptor:rpd error:&err];
        rpd.fragmentFunction = [lib newFunctionWithName:@"fs_heavy_sample"];
        id<MTLRenderPipelineState> pHeavySample = [dev newRenderPipelineStateWithDescriptor:rpd error:&err];
        rpd.fragmentFunction = [lib newFunctionWithName:@"fs_copy"];
        id<MTLRenderPipelineState> pCopy = [dev newRenderPipelineStateWithDescriptor:rpd error:&err];

        id<MTLComputePipelineState> cHeavyFill = [dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"k_heavy_fill"] error:&err];
        id<MTLComputePipelineState> cRead      = [dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"k_read"] error:&err];

        if (!pHeavyGreen || !pRed || !pGreen || !pHeavySample || !pCopy || !cHeavyFill || !cRead) {
            fprintf(stderr, "ERROR creating PSOs\n");
            return 2;
        }

        const NSUInteger W = 256, H = 256;
        int heavy = 3000;

        if (compositorEvTest) {
            int compFails = 0;
            id<MTLCommandQueue> q2c = [dev newCommandQueue];
            id<MTLEvent> ev = [dev newEvent];

            // 1. Verify WindowServer minimal surface (Render/Blit/enqueue NOT in libv9hdr10sync.dylib)
            id<MTLCommandBuffer> cbChk = [q1 commandBuffer];
            id<MTLBlitCommandEncoder> beChk = [cbChk blitCommandEncoder];
            Class clsCB = object_getClass(cbChk);
            Class clsBE = object_getClass(beChk);
            [beChk endEncoding];
            [cbChk commit]; [cbChk waitUntilCompleted];

            SEL chkSelsCB[2] = {
                sel_registerName("renderCommandEncoderWithDescriptor:"),
                sel_registerName("enqueue")
            };
            BOOL hookedHdr = NO;
            for (int k = 0; k < 2; k++) {
                Method m = class_getInstanceMethod(clsCB, chkSelsCB[k]);
                IMP imp = m ? method_getImplementation(m) : NULL;
                Dl_info info = {0};
                if (imp) dladdr((const void *)imp, &info);
                if (info.dli_fname && strstr(info.dli_fname, "libv9hdr10sync.dylib") != NULL) hookedHdr = YES;
            }
            Method mBe = class_getInstanceMethod(clsBE, sel_registerName("copyFromTexture:sourceSlice:sourceLevel:sourceOrigin:sourceSize:toTexture:destinationSlice:destinationLevel:destinationOrigin:"));
            IMP impBe = mBe ? method_getImplementation(mBe) : NULL;
            Dl_info infoBe = {0};
            if (impBe) dladdr((const void *)impBe, &infoBe);
            if (infoBe.dli_fname && strstr(infoBe.dli_fname, "libv9hdr10sync.dylib") != NULL) hookedHdr = YES;

            printf("%-38s %s (unexpectedHdrHooks=%d)\n", "W0_Compositor_MinimalSurface",
                   !hookedHdr ? "PASS" : "FAIL", hookedHdr ? 1 : 0);
            if (hookedHdr) compFails++;

            // 2. Verify 'l10r' + encodeWaitForEvent does NOT deadlock inside WindowServer (commit returns immediately)
            uint64_t t0 = now_ms();
            id<MTLTexture> l10r = make_iosurf_tex(dev, MTLPixelFormatRGB10A2Unorm, 0x6c313072U, 4, W, H,
                                                  MTLStorageModeManaged, MTLTextureUsageShaderWrite | MTLTextureUsageShaderRead);
            id<MTLCommandBuffer> cb1 = [q1 commandBuffer];
            [cb1 encodeWaitForEvent:ev value:1];
            id<MTLComputeCommandEncoder> ce = [cb1 computeCommandEncoder];
            [ce setComputePipelineState:cHeavyFill];
            [ce setTexture:l10r atIndex:0];
            [ce setBytes:&heavy length:sizeof(heavy) atIndex:0];
            [ce dispatchThreads:MTLSizeMake(W, H, 1) threadsPerThreadgroup:MTLSizeMake(16, 16, 1)];
            [ce endEncoding];
            [cb1 commit];
            uint64_t commitMs = now_ms() - t0;

            id<MTLCommandBuffer> cb2 = [q2c commandBuffer];
            [cb2 encodeSignalEvent:ev value:1];
            [cb2 commit];
            [cb1 waitUntilCompleted];
            [cb2 waitUntilCompleted];
            uint64_t totalMs = now_ms() - t0;

            BOOL okW1 = (commitMs < 100 && totalMs < 200);
            printf("%-38s %s (commit=%llums total=%llums)\n", "W1_Compositor_HDR10_EventWait_NoDeadlock",
                   okW1 ? "PASS" : "FAIL", (unsigned long long)commitMs, (unsigned long long)totalMs);
            if (!okW1) compFails++;
            return (compFails == 0) ? 0 : 1;
        }

        if (singleQOnly) {
            id<MTLTexture> sTex = make_iosurf_tex(dev, MTLPixelFormatBGRA8Unorm, 0x42475241U, 4, W, H,
                                                  MTLStorageModeManaged, MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead);
            id<MTLTexture> outTex = make_priv_tex(dev, W, H);
            double t0 = CFAbsoluteTimeGetCurrent();
            int fails = 0;
            for (int i = 0; i < 50; i++) {
                @autoreleasepool {
                    id<MTLCommandBuffer> cb = [q1 commandBuffer];
                    MTLRenderPassDescriptor *rp1 = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp1.colorAttachments[0].texture = sTex;
                    rp1.colorAttachments[0].loadAction = MTLLoadActionClear;
                    rp1.colorAttachments[0].clearColor = MTLClearColorMake(1, 0, 0, 1);
                    rp1.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> r1 = [cb renderCommandEncoderWithDescriptor:rp1];
                    [r1 setRenderPipelineState:pGreen];
                    [r1 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [r1 endEncoding];

                    MTLRenderPassDescriptor *rp2 = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp2.colorAttachments[0].texture = outTex;
                    rp2.colorAttachments[0].loadAction = MTLLoadActionClear;
                    rp2.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> r2 = [cb renderCommandEncoderWithDescriptor:rp2];
                    [r2 setRenderPipelineState:pCopy];
                    [r2 setFragmentTexture:sTex atIndex:0];
                    [r2 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [r2 endEncoding];
                    [cb commit];
                    [cb waitUntilCompleted];
                }
            }
            double ms = (CFAbsoluteTimeGetCurrent() - t0) * 1000.0;
            if (check_green_bgra8(dev, q1, outTex) > 0) fails++;
            printf("F6_SingleQ_BGRA_Timing_50              fail=%2d/1 (%.1f ms)\n", fails, ms);
            return (fails == 0) ? 0 : 1;
        }

        id<MTLCommandQueue> q2 = [dev newCommandQueue];
        id<MTLCommandQueue> qChk = [dev newCommandQueue];
        int failedCases = 0;

        // F2: CrossQ IOSurf RGhA Compute(q1) -> Render(q2)
        {
            int fails = 0, maxBad = 0;
            for (int i = 0; i < 20; i++) {
                @autoreleasepool {
                    id<MTLTexture> s = make_iosurf_tex(dev, MTLPixelFormatRGBA16Float, 0x52476841U, 8, W, H,
                                                       MTLStorageModeManaged, MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite);
                    id<MTLTexture> out = make_priv_tex(dev, W, H);
                    id<MTLCommandBuffer> cb1 = [q1 commandBuffer];
                    id<MTLComputeCommandEncoder> c = [cb1 computeCommandEncoder];
                    [c setComputePipelineState:cHeavyFill];
                    [c setTexture:s atIndex:0];
                    [c setBytes:&heavy length:sizeof(heavy) atIndex:0];
                    [c dispatchThreads:MTLSizeMake(W, H, 1) threadsPerThreadgroup:MTLSizeMake(16, 16, 1)];
                    [c endEncoding];
                    [cb1 commit];

                    id<MTLCommandBuffer> cb2 = [q2 commandBuffer];
                    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp.colorAttachments[0].texture = out;
                    rp.colorAttachments[0].loadAction = MTLLoadActionClear;
                    rp.colorAttachments[0].clearColor = MTLClearColorMake(1, 0, 0, 1);
                    rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> r = [cb2 renderCommandEncoderWithDescriptor:rp];
                    [r setRenderPipelineState:pCopy];
                    [r setFragmentTexture:s atIndex:0];
                    [r drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [r endEncoding];
                    [cb2 commit]; [cb2 waitUntilCompleted]; [cb1 waitUntilCompleted];

                    int bad = check_green_bgra8(dev, qChk, out);
                    if (bad > 0) { fails++; if (bad > maxBad) maxBad = bad; }
                }
            }
            printf("%-38s fail=%2d/20 maxBad=%-7d\n", "F2_CrossQ_IOSurf_RGhA_Comp->Render", fails, maxBad);
            if (fails > 0) failedCases++;
        }

        // F3: CrossQ IOSurf BGRA Render(q1) -> Render(q2)
        {
            int fails = 0, maxBad = 0;
            for (int i = 0; i < 20; i++) {
                @autoreleasepool {
                    id<MTLTexture> s = make_iosurf_tex(dev, MTLPixelFormatBGRA8Unorm, 0x42475241U, 4, W, H,
                                                       MTLStorageModeManaged, MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead);
                    id<MTLTexture> out = make_priv_tex(dev, W, H);
                    id<MTLCommandBuffer> cb1 = [q1 commandBuffer];
                    MTLRenderPassDescriptor *rp1 = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp1.colorAttachments[0].texture = s;
                    rp1.colorAttachments[0].loadAction = MTLLoadActionClear;
                    rp1.colorAttachments[0].clearColor = MTLClearColorMake(1, 0, 0, 1);
                    rp1.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> r1 = [cb1 renderCommandEncoderWithDescriptor:rp1];
                    [r1 setRenderPipelineState:pHeavyGreen];
                    [r1 setFragmentBytes:&heavy length:sizeof(heavy) atIndex:0];
                    [r1 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [r1 endEncoding];
                    [cb1 commit];

                    id<MTLCommandBuffer> cb2 = [q2 commandBuffer];
                    MTLRenderPassDescriptor *rp2 = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp2.colorAttachments[0].texture = out;
                    rp2.colorAttachments[0].loadAction = MTLLoadActionClear;
                    rp2.colorAttachments[0].clearColor = MTLClearColorMake(1, 0, 0, 1);
                    rp2.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> r2 = [cb2 renderCommandEncoderWithDescriptor:rp2];
                    [r2 setRenderPipelineState:pCopy];
                    [r2 setFragmentTexture:s atIndex:0];
                    [r2 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [r2 endEncoding];
                    [cb2 commit]; [cb2 waitUntilCompleted]; [cb1 waitUntilCompleted];

                    int bad = check_green_bgra8(dev, qChk, out);
                    if (bad > 0) { fails++; if (bad > maxBad) maxBad = bad; }
                }
            }
            printf("%-38s fail=%2d/20 maxBad=%-7d\n", "F3_CrossQ_IOSurf_BGRA_Render->Render", fails, maxBad);
            if (fails > 0) failedCases++;
        }

        // F4: CrossQ IOSurf BGRA Render(q1) -> Compute(q2)
        {
            int fails = 0, maxBad = 0;
            for (int i = 0; i < 20; i++) {
                @autoreleasepool {
                    id<MTLTexture> s = make_iosurf_tex(dev, MTLPixelFormatBGRA8Unorm, 0x42475241U, 4, W, H,
                                                       MTLStorageModeManaged, MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead);
                    id<MTLTexture> out = make_priv_tex(dev, W, H);
                    id<MTLCommandBuffer> cb1 = [q1 commandBuffer];
                    MTLRenderPassDescriptor *rp1 = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp1.colorAttachments[0].texture = s;
                    rp1.colorAttachments[0].loadAction = MTLLoadActionClear;
                    rp1.colorAttachments[0].clearColor = MTLClearColorMake(1, 0, 0, 1);
                    rp1.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> r1 = [cb1 renderCommandEncoderWithDescriptor:rp1];
                    [r1 setRenderPipelineState:pHeavyGreen];
                    [r1 setFragmentBytes:&heavy length:sizeof(heavy) atIndex:0];
                    [r1 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [r1 endEncoding];
                    [cb1 commit];

                    id<MTLCommandBuffer> cb2 = [q2 commandBuffer];
                    id<MTLComputeCommandEncoder> c = [cb2 computeCommandEncoder];
                    [c setComputePipelineState:cRead];
                    [c setTexture:s atIndex:0];
                    [c setTexture:out atIndex:1];
                    [c dispatchThreads:MTLSizeMake(W, H, 1) threadsPerThreadgroup:MTLSizeMake(16, 16, 1)];
                    [c endEncoding];
                    [cb2 commit]; [cb2 waitUntilCompleted]; [cb1 waitUntilCompleted];

                    int bad = check_green_bgra8(dev, qChk, out);
                    if (bad > 0) { fails++; if (bad > maxBad) maxBad = bad; }
                }
            }
            printf("%-38s fail=%2d/20 maxBad=%-7d\n", "F4_CrossQ_IOSurf_BGRA_Render->Comp", fails, maxBad);
            if (fails > 0) failedCases++;
        }

        // F5: CrossQ IOSurf BGRA WAR (q1 slow reads green s, q2 immediately overwrites s with red)
        {
            int fails = 0, maxBad = 0;
            for (int i = 0; i < 20; i++) {
                @autoreleasepool {
                    id<MTLTexture> s = make_iosurf_tex(dev, MTLPixelFormatBGRA8Unorm, 0x42475241U, 4, W, H,
                                                       MTLStorageModeManaged, MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead);
                    id<MTLTexture> out = make_priv_tex(dev, W, H);

                    // Initialize s to solid green & wait
                    id<MTLCommandBuffer> cb0 = [qChk commandBuffer];
                    MTLRenderPassDescriptor *rp0 = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp0.colorAttachments[0].texture = s;
                    rp0.colorAttachments[0].loadAction = MTLLoadActionClear;
                    rp0.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> r0 = [cb0 renderCommandEncoderWithDescriptor:rp0];
                    [r0 setRenderPipelineState:pGreen];
                    [r0 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [r0 endEncoding];
                    [cb0 commit]; [cb0 waitUntilCompleted];

                    // q1 slow Render reads s -> out
                    id<MTLCommandBuffer> cb1 = [q1 commandBuffer];
                    MTLRenderPassDescriptor *rp1 = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp1.colorAttachments[0].texture = out;
                    rp1.colorAttachments[0].loadAction = MTLLoadActionClear;
                    rp1.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> r1 = [cb1 renderCommandEncoderWithDescriptor:rp1];
                    [r1 setRenderPipelineState:pHeavySample];
                    [r1 setFragmentTexture:s atIndex:0];
                    [r1 setFragmentBytes:&heavy length:sizeof(heavy) atIndex:0];
                    [r1 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [r1 endEncoding];
                    [cb1 commit];

                    // q2 immediately overwrites s with RED
                    id<MTLCommandBuffer> cb2 = [q2 commandBuffer];
                    MTLRenderPassDescriptor *rp2 = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp2.colorAttachments[0].texture = s;
                    rp2.colorAttachments[0].loadAction = MTLLoadActionClear;
                    rp2.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> r2 = [cb2 renderCommandEncoderWithDescriptor:rp2];
                    [r2 setRenderPipelineState:pRed];
                    [r2 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [r2 endEncoding];
                    [cb2 commit];

                    [cb1 waitUntilCompleted]; [cb2 waitUntilCompleted];
                    int bad = check_green_bgra8(dev, qChk, out);
                    if (bad > 0) { fails++; if (bad > maxBad) maxBad = bad; }
                }
            }
            printf("%-38s fail=%2d/20 maxBad=%-7d\n", "F5_CrossQ_IOSurf_BGRA_WAR", fails, maxBad);
            if (fails > 0) failedCases++;
        }

        // F7: CrossQ Blit Copy (copyFromTexture -> 'BGRA' IOSurface on q1, Render read on q2)
        {
            int fails = 0, maxBad = 0;
            for (int i = 0; i < 20; i++) {
                @autoreleasepool {
                    id<MTLTexture> priv = make_priv_tex(dev, W, H);
                    id<MTLTexture> s = make_iosurf_tex(dev, MTLPixelFormatBGRA8Unorm, 0x42475241U, 4, W, H,
                                                       MTLStorageModeManaged, MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead);
                    id<MTLTexture> out = make_priv_tex(dev, W, H);

                    // Pre-clear s to RED synchronously so stale read is deterministic on race
                    id<MTLCommandBuffer> cb0 = [qChk commandBuffer];
                    MTLRenderPassDescriptor *rp0 = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp0.colorAttachments[0].texture = s;
                    rp0.colorAttachments[0].loadAction = MTLLoadActionClear;
                    rp0.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> r0 = [cb0 renderCommandEncoderWithDescriptor:rp0];
                    [r0 setRenderPipelineState:pRed];
                    [r0 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [r0 endEncoding];
                    [cb0 commit]; [cb0 waitUntilCompleted];

                    // q1: heavy Render green -> priv, then Blit copy priv -> s
                    id<MTLCommandBuffer> cb1 = [q1 commandBuffer];
                    MTLRenderPassDescriptor *rp1 = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp1.colorAttachments[0].texture = priv;
                    rp1.colorAttachments[0].loadAction = MTLLoadActionClear;
                    rp1.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> r1 = [cb1 renderCommandEncoderWithDescriptor:rp1];
                    [r1 setRenderPipelineState:pHeavyGreen];
                    [r1 setFragmentBytes:&heavy length:sizeof(heavy) atIndex:0];
                    [r1 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [r1 endEncoding];
                    id<MTLBlitCommandEncoder> b1 = [cb1 blitCommandEncoder];
                    [b1 copyFromTexture:priv sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0)
                             sourceSize:MTLSizeMake(W,H,1) toTexture:s destinationSlice:0 destinationLevel:0
                      destinationOrigin:MTLOriginMake(0,0,0)];
                    [b1 endEncoding];
                    [cb1 commit];

                    // q2: immediately Render-read s -> out
                    id<MTLCommandBuffer> cb2 = [q2 commandBuffer];
                    MTLRenderPassDescriptor *rp2 = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp2.colorAttachments[0].texture = out;
                    rp2.colorAttachments[0].loadAction = MTLLoadActionClear;
                    rp2.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> r2 = [cb2 renderCommandEncoderWithDescriptor:rp2];
                    [r2 setRenderPipelineState:pCopy];
                    [r2 setFragmentTexture:s atIndex:0];
                    [r2 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [r2 endEncoding];
                    [cb2 commit]; [cb2 waitUntilCompleted]; [cb1 waitUntilCompleted];

                    int bad = check_green_bgra8(dev, qChk, out);
                    if (bad > 0) { fails++; if (bad > maxBad) maxBad = bad; }
                }
            }
            printf("%-38s fail=%2d/20 maxBad=%-7d\n", "F7_BlitCopy_CrossQ_BGRA", fails, maxBad);
            if (fails > 0) failedCases++;
        }

        // D1: Per-queue eventWait hazard anti-deadlock (cb0 waits on ev from cb2, cb1 follows cb0 on q1)
        {
            id<MTLEvent> ev = [dev newEvent];
            uint64_t t0 = now_ms();
            id<MTLTexture> s = make_iosurf_tex(dev, MTLPixelFormatBGRA8Unorm, 0x42475241U, 4, W, H,
                                               MTLStorageModeManaged, MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead);
            id<MTLTexture> out = make_priv_tex(dev, W, H);

            id<MTLCommandBuffer> cb0 = [q1 commandBuffer];
            [cb0 encodeWaitForEvent:ev value:1];
            [cb0 commit];

            id<MTLCommandBuffer> cb1 = [q1 commandBuffer];
            MTLRenderPassDescriptor *rp1 = [MTLRenderPassDescriptor renderPassDescriptor];
            rp1.colorAttachments[0].texture = s;
            rp1.colorAttachments[0].loadAction = MTLLoadActionClear;
            rp1.colorAttachments[0].storeAction = MTLStoreActionStore;
            id<MTLRenderCommandEncoder> r1 = [cb1 renderCommandEncoderWithDescriptor:rp1];
            [r1 setRenderPipelineState:pGreen];
            [r1 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
            [r1 endEncoding];
            [cb1 commit];

            id<MTLCommandBuffer> cb2 = [q2 commandBuffer];
            MTLRenderPassDescriptor *rp2 = [MTLRenderPassDescriptor renderPassDescriptor];
            rp2.colorAttachments[0].texture = out;
            rp2.colorAttachments[0].loadAction = MTLLoadActionClear;
            rp2.colorAttachments[0].storeAction = MTLStoreActionStore;
            id<MTLRenderCommandEncoder> r2 = [cb2 renderCommandEncoderWithDescriptor:rp2];
            [r2 setRenderPipelineState:pCopy];
            [r2 setFragmentTexture:s atIndex:0];
            [r2 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
            [r2 endEncoding];
            [cb2 encodeSignalEvent:ev value:1];
            [cb2 commit];

            [cb2 waitUntilCompleted];
            [cb1 waitUntilCompleted];
            [cb0 waitUntilCompleted];
            uint64_t dt = now_ms() - t0;
            BOOL ok = (dt < 250);
            printf("%-38s %s (elapsed=%llums)\n", "D1_PerQ_EventWait_NoDeadlock",
                   ok ? "PASS" : "FAIL", (unsigned long long)dt);
            if (!ok) failedCases++;
        }

        // D2: Enqueued uncommitted CB ahead on q1 anti-deadlock
        {
            uint64_t t0 = now_ms();
            id<MTLTexture> s = make_iosurf_tex(dev, MTLPixelFormatBGRA8Unorm, 0x42475241U, 4, W, H,
                                               MTLStorageModeManaged, MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead);
            id<MTLTexture> out = make_priv_tex(dev, W, H);

            id<MTLCommandBuffer> cb0 = [q1 commandBuffer];
            [cb0 enqueue];

            id<MTLCommandBuffer> cb1 = [q1 commandBuffer];
            MTLRenderPassDescriptor *rp1 = [MTLRenderPassDescriptor renderPassDescriptor];
            rp1.colorAttachments[0].texture = s;
            rp1.colorAttachments[0].loadAction = MTLLoadActionClear;
            rp1.colorAttachments[0].storeAction = MTLStoreActionStore;
            id<MTLRenderCommandEncoder> r1 = [cb1 renderCommandEncoderWithDescriptor:rp1];
            [r1 setRenderPipelineState:pGreen];
            [r1 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
            [r1 endEncoding];
            [cb1 commit];

            id<MTLCommandBuffer> cb2 = [q2 commandBuffer];
            MTLRenderPassDescriptor *rp2 = [MTLRenderPassDescriptor renderPassDescriptor];
            rp2.colorAttachments[0].texture = out;
            rp2.colorAttachments[0].loadAction = MTLLoadActionClear;
            rp2.colorAttachments[0].storeAction = MTLStoreActionStore;
            id<MTLRenderCommandEncoder> r2 = [cb2 renderCommandEncoderWithDescriptor:rp2];
            [r2 setRenderPipelineState:pCopy];
            [r2 setFragmentTexture:s atIndex:0];
            [r2 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
            [r2 endEncoding];
            [cb2 commit];
            [cb2 waitUntilCompleted];

            [cb0 commit];
            [cb1 waitUntilCompleted];
            [cb0 waitUntilCompleted];
            uint64_t dt = now_ms() - t0;
            BOOL ok = (dt < 250);
            printf("%-38s %s (elapsed=%llums)\n", "D2_Enqueued_Uncommitted_NoDeadlock",
                   ok ? "PASS" : "FAIL", (unsigned long long)dt);
            if (!ok) failedCases++;
        }

        // S1: Syphon.framework lazy dlopen hook verification
        {
            const char *syphonPath = "/Applications/OBS.app/Contents/Frameworks/Syphon.framework/Versions/A/Syphon";
            void *h = dlopen(syphonPath, RTLD_NOW);
            if (!h) {
                printf("S1_Syphon_LazyLoad_HookCheck          SKIP (OBS Syphon.framework not found)\n");
            } else {
                // Trigger a Metal command buffer commit so g_syphon_check_pending installs Syphon hooks
                id<MTLCommandBuffer> cb = [q1 commandBuffer];
                [cb commit];
                [cb waitUntilCompleted];

                Class clsCore = objc_getClass("SyphonServerRendererCoreGL");
                Class clsLeg  = objc_getClass("SyphonServerRendererLegacyGL");
                SEL selFlush  = sel_registerName("flush");
                Method mCore  = clsCore ? class_getInstanceMethod(clsCore, selFlush) : NULL;
                Method mLeg   = clsLeg  ? class_getInstanceMethod(clsLeg, selFlush)  : NULL;
                IMP impCore   = mCore ? method_getImplementation(mCore) : NULL;
                IMP impLeg    = mLeg  ? method_getImplementation(mLeg)  : NULL;

                Dl_info infoCore = {0}, infoLeg = {0};
                if (impCore) dladdr((const void *)impCore, &infoCore);
                if (impLeg)  dladdr((const void *)impLeg,  &infoLeg);
                const char *imgCore = infoCore.dli_fname ? infoCore.dli_fname : "?";
                const char *imgLeg  = infoLeg.dli_fname  ? infoLeg.dli_fname  : "?";

                BOOL expectSwizzled = (getenv("V9HDR10_SYNC_DISABLE") == NULL || getenv("V9HDR10_V42_FORCE") != NULL || getenv("V9HDR10_V45_FORCE") != NULL || getenv("V9HDR10_V47_FORCE") != NULL);
                BOOL coreInV9 = (strstr(imgCore, "libv9hdr10sync.dylib") != NULL);
                BOOL legInV9  = (strstr(imgLeg,  "libv9hdr10sync.dylib") != NULL);
                BOOL ok = expectSwizzled ? (coreInV9 && legInV9) : (!coreInV9 && !legInV9);
                printf("S1_Syphon_LazyLoad_HookCheck          %s (coreInV9=%d [%s], legInV9=%d [%s])\n",
                       ok ? "PASS" : "FAIL", coreInV9 ? 1 : 0, imgCore, legInV9 ? 1 : 0, imgLeg);
                if (!ok) failedCases++;
            }
        }

        printf("\nSUMMARY: failedCases=%d\n", failedCases);
        return (failedCases == 0) ? 0 : 1;
    }
}
