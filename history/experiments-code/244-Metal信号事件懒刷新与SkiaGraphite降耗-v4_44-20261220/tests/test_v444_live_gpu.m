#import <Foundation/Foundation.h>
#import <IOSurface/IOSurface.h>
#import <Metal/Metal.h>
#include <assert.h>
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef void (*InitStatsFn)(uint64_t *bcs_drains, uint64_t *split_waits, uint64_t *throttled);
typedef void (*DepFlushStatsFn)(uint64_t *ok, uint64_t *failed);

static id<MTLTexture> make_iosurface_bgra(id<MTLDevice> dev, NSUInteger w, NSUInteger h, IOSurfaceRef *outSurf) {
    NSDictionary *props = @{
        (id)kIOSurfaceWidth: @(w),
        (id)kIOSurfaceHeight: @(h),
        (id)kIOSurfaceBytesPerElement: @4,
        (id)kIOSurfaceBytesPerRow: @(w * 4),
        (id)kIOSurfaceAllocSize: @(w * h * 4),
        (id)kIOSurfacePixelFormat: @(0x42475241U),
    };
    IOSurfaceRef s = IOSurfaceCreate((__bridge CFDictionaryRef)props);
    assert(s != NULL);
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                  width:w height:h mipmapped:NO];
    td.storageMode = MTLStorageModeManaged;
    td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    id<MTLTexture> tex = [dev newTextureWithDescriptor:td iosurface:s plane:0];
    assert(tex != nil);
    if (outSurf) *outSurf = s;
    else CFRelease(s);
    return tex;
}

static id<MTLTexture> make_priv_bgra(id<MTLDevice> dev, NSUInteger w, NSUInteger h) {
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                  width:w height:h mipmapped:NO];
    td.storageMode = MTLStorageModePrivate;
    td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
    id<MTLTexture> tex = [dev newTextureWithDescriptor:td];
    assert(tex != nil);
    return tex;
}

static int check_green_buf(id<MTLDevice> dev, id<MTLCommandQueue> q, id<MTLTexture> tex) {
    NSUInteger w = tex.width, h = tex.height;
    id<MTLBuffer> buf = [dev newBufferWithLength:w * h * 4 options:MTLResourceStorageModeShared];
    id<MTLCommandBuffer> cb = [q commandBuffer];
    id<MTLBlitCommandEncoder> be = [cb blitCommandEncoder];
    [be copyFromTexture:tex sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0, 0, 0)
             sourceSize:MTLSizeMake(w, h, 1) toBuffer:buf destinationOffset:0
     destinationBytesPerRow:w * 4 destinationBytesPerImage:w * h * 4];
    [be endEncoding];
    [cb commit];
    [cb waitUntilCompleted];
    assert(cb.status == MTLCommandBufferStatusCompleted);
    const uint8_t *p = (const uint8_t *)buf.contents;
    int bad = 0;
    for (NSUInteger i = 0; i < w * h; i++) {
        if (!(p[i * 4 + 1] > 200 && p[i * 4 + 2] < 50 && p[i * 4 + 0] < 50)) bad++;
    }
    [buf release];
    return bad;
}

int main(void) {
    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        assert(dev != nil);

        InitStatsFn getStats = (InitStatsFn)dlsym(RTLD_DEFAULT, "v9mtlinitfix_get_stats");
        DepFlushStatsFn getDepStats = (DepFlushStatsFn)dlsym(RTLD_DEFAULT, "v9mtlinitfix_get_dependency_flush_stats");
        if (!getStats || !getDepStats) {
            void *h = dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib", RTLD_NOLOAD | RTLD_LAZY);
            assert(h != NULL);
            getStats = (InitStatsFn)dlsym(h, "v9mtlinitfix_get_stats");
            getDepStats = (DepFlushStatsFn)dlsym(h, "v9mtlinitfix_get_dependency_flush_stats");
        }
        assert(getStats != NULL && getDepStats != NULL);
        Dl_info info = {0};
        assert(dladdr((const void *)getStats, &info) && info.dli_fname);
        printf("[INFO] v9mtlinitfix loaded from: %s\n", info.dli_fname);

        NSError *err = nil;
        NSString *src =
            @"#include <metal_stdlib>\nusing namespace metal;\n"
            @"struct VOut { float4 pos [[position]]; };\n"
            @"vertex VOut vs(uint vid [[vertex_id]]) {\n"
            @"  float2 p[3] = { float2(-1,-1), float2(3,-1), float2(-1,3) };\n"
            @"  VOut o; o.pos = float4(p[vid], 0, 1); return o;\n"
            @"}\n"
            @"fragment float4 fs_heavy(VOut in [[stage_in]], constant int &iters [[buffer(0)]]) {\n"
            @"  float acc = 0.0;\n"
            @"  for (int i = 0; i < iters; i++) acc += sin(float(i) * 0.001 + in.pos.x * 0.0001) * 1e-6;\n"
            @"  return float4(0.0, clamp(1.0 + acc, 0.95, 1.0), 0.0, 1.0);\n"
            @"}\n"
            @"kernel void cs_copy(texture2d<float, access::read> src [[texture(0)]],\n"
            @"                    texture2d<float, access::write> dst [[texture(1)]],\n"
            @"                    uint2 gid [[thread_position_in_grid]]) {\n"
            @"  if (gid.x < dst.get_width() && gid.y < dst.get_height()) dst.write(src.read(gid), gid);\n"
            @"}\n"
            @"kernel void cs_inc(device uint *buf [[buffer(0)]], uint id [[thread_position_in_grid]]) {\n"
            @"  buf[id] = buf[id] + 1u;\n"
            @"}\n";
        id<MTLLibrary> lib = [dev newLibraryWithSource:src options:nil error:&err];
        assert(lib && !err);

        MTLRenderPipelineDescriptor *rpd = [MTLRenderPipelineDescriptor new];
        rpd.vertexFunction = [[lib newFunctionWithName:@"vs"] autorelease];
        rpd.fragmentFunction = [[lib newFunctionWithName:@"fs_heavy"] autorelease];
        rpd.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
        id<MTLRenderPipelineState> rpHeavy = [dev newRenderPipelineStateWithDescriptor:rpd error:&err];
        assert(rpHeavy && !err);
        [rpd release];

        id<MTLComputePipelineState> cpCopy = [dev newComputePipelineStateWithFunction:[[lib newFunctionWithName:@"cs_copy"] autorelease] error:&err];
        id<MTLComputePipelineState> cpInc  = [dev newComputePipelineStateWithFunction:[[lib newFunctionWithName:@"cs_inc"] autorelease] error:&err];
        assert(cpCopy && cpInc && !err);

        id<MTLCommandQueue> q1 = [dev newCommandQueue];
        id<MTLCommandQueue> q2 = [dev newCommandQueue];
        id<MTLSharedEvent> sev = [dev newSharedEvent];
        uint64_t evVal = 1;

        // =========================================================================
        // TEST 1: Pure-RCS SkiaGraphite pattern (120 frames IOSurface + encodeSignalEvent)
        // Must produce EXACTLY ZERO BCS drains and 100% correct pixels on CPU IOSurfaceLock!
        // =========================================================================
        {
            IOSurfaceRef surf = NULL;
            id<MTLTexture> ioTex = make_iosurface_bgra(dev, 256, 256, &surf);
            uint64_t d0 = 0, w0 = 0, t0 = 0, d1 = 0, w1 = 0, t1 = 0;
            getStats(&d0, &w0, &t0);
            int heavy = 100;
            for (int i = 0; i < 120; i++) {
                @autoreleasepool {
                    id<MTLCommandBuffer> cb = [q1 commandBuffer];
                    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp.colorAttachments[0].texture = ioTex;
                    rp.colorAttachments[0].loadAction = MTLLoadActionClear;
                    rp.colorAttachments[0].clearColor = MTLClearColorMake(1.0, 0.0, 0.0, 1.0);
                    rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
                    [re setRenderPipelineState:rpHeavy];
                    [re setFragmentBytes:&heavy length:sizeof(heavy) atIndex:0];
                    [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [re endEncoding];
                    [cb encodeSignalEvent:sev value:evVal++];
                    [cb commit];
                    if (i == 119) [cb waitUntilCompleted];
                }
            }
            getStats(&d1, &w1, &t1);
            // Also verify CPU IOSurfaceLock readback after completion (no stale red pixels)
            IOSurfaceLock(surf, kIOSurfaceLockReadOnly, NULL);
            const uint8_t *base = (const uint8_t *)IOSurfaceGetBaseAddress(surf);
            size_t bpr = IOSurfaceGetBytesPerRow(surf);
            int badCpu = 0;
            for (size_t y = 0; y < 256; y++) {
                const uint8_t *row = base + y * bpr;
                for (size_t x = 0; x < 256; x++) {
                    if (!(row[x * 4 + 1] > 200 && row[x * 4 + 2] < 50 && row[x * 4 + 0] < 50)) badCpu++;
                }
            }
            IOSurfaceUnlock(surf, kIOSurfaceLockReadOnly, NULL);
            printf("[T1] Pure-RCS 120x IOSurface+encodeSignalEvent: dDrains=%llu badCpuPx=%d\n",
                   (unsigned long long)(d1 - d0), badCpu);
            assert((d1 - d0) == 0);
            assert(badCpu == 0);
            [ioTex release];
            CFRelease(surf);
        }

        // =========================================================================
        // TEST 2: Cross-queue MTLSharedEvent Heavy Render (q1) -> Wait + Compute (q2)
        // Producer does 0 drains; consumer q2 drains right after waitEvent before compute!
        // =========================================================================
        {
            id<MTLTexture> t1 = make_priv_bgra(dev, 256, 256);
            id<MTLTexture> t2 = make_priv_bgra(dev, 256, 256);
            int heavy = 3500;
            int fail = 0;
            uint64_t d0 = 0, w0 = 0, t0 = 0, d1 = 0, w1 = 0, t1s = 0;
            uint64_t df0 = 0, dfail0 = 0, df1 = 0, dfail1 = 0;
            getStats(&d0, &w0, &t0);
            getDepStats(&df0, &dfail0);
            for (int it = 0; it < 25; it++) {
                @autoreleasepool {
                    // Poison t1 to red first
                    id<MTLCommandBuffer> cb0 = [q1 commandBuffer];
                    MTLRenderPassDescriptor *rp0 = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp0.colorAttachments[0].texture = t1;
                    rp0.colorAttachments[0].loadAction = MTLLoadActionClear;
                    rp0.colorAttachments[0].clearColor = MTLClearColorMake(1.0, 0.0, 0.0, 1.0);
                    rp0.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> re0 = [cb0 renderCommandEncoderWithDescriptor:rp0];
                    [re0 endEncoding];
                    [cb0 commit];
                    [cb0 waitUntilCompleted];

                    uint64_t v = evVal++;
                    id<MTLCommandBuffer> cb1 = [q1 commandBuffer];
                    MTLRenderPassDescriptor *rp1 = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp1.colorAttachments[0].texture = t1;
                    rp1.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                    rp1.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> re1 = [cb1 renderCommandEncoderWithDescriptor:rp1];
                    [re1 setRenderPipelineState:rpHeavy];
                    [re1 setFragmentBytes:&heavy length:sizeof(heavy) atIndex:0];
                    [re1 drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [re1 endEncoding];
                    [cb1 encodeSignalEvent:sev value:v];
                    [cb1 commit];

                    id<MTLCommandBuffer> cb2 = [q2 commandBuffer];
                    [cb2 encodeWaitForEvent:sev value:v];
                    id<MTLComputeCommandEncoder> ce = [cb2 computeCommandEncoder];
                    [ce setComputePipelineState:cpCopy];
                    [ce setTexture:t1 atIndex:0];
                    [ce setTexture:t2 atIndex:1];
                    [ce dispatchThreads:MTLSizeMake(256, 256, 1) threadsPerThreadgroup:MTLSizeMake(16, 16, 1)];
                    [ce endEncoding];
                    [cb2 commit];
                    [cb2 waitUntilCompleted];
                    [cb1 waitUntilCompleted];

                    if (check_green_buf(dev, q1, t2) > 0) fail++;
                }
            }
            getStats(&d1, &w1, &t1s);
            getDepStats(&df1, &dfail1);
            uint64_t dTotal = d1 - d0;
            uint64_t dDepTail = df1 - df0;
            printf("[T2] Cross-Q MTLSharedEvent HeavyRender->Compute (25 iters): fail=%d/25 dDrains=%llu (consumer=%llu depTailCCS=%llu)\n",
                   fail, (unsigned long long)dTotal, (unsigned long long)(dTotal - dDepTail), (unsigned long long)dDepTail);
            assert(fail == 0);
            assert((dTotal - dDepTail) == 25);
            assert(dDepTail == 25);
            [t1 release];
            [t2 release];
        }

        // =========================================================================
        // TEST 3: Pure-CCS pipelined burst (50 CBs on q2 after prior RCS) -> ONLY 1 drain!
        // =========================================================================
        {
            id<MTLBuffer> buf = [dev newBufferWithLength:256 * sizeof(uint32_t) options:MTLResourceStorageModeShared];
            memset(buf.contents, 0, 256 * sizeof(uint32_t));
            uint64_t d0 = 0, w0 = 0, t0 = 0, d1 = 0, w1 = 0, t1s = 0;
            getStats(&d0, &w0, &t0);
            id<MTLCommandBuffer> last = nil;
            for (int i = 0; i < 50; i++) {
                @autoreleasepool {
                    id<MTLCommandBuffer> cb = [q2 commandBuffer];
                    id<MTLComputeCommandEncoder> ce = [cb computeCommandEncoder];
                    [ce setComputePipelineState:cpInc];
                    [ce setBuffer:buf offset:0 atIndex:0];
                    [ce dispatchThreads:MTLSizeMake(256, 1, 1) threadsPerThreadgroup:MTLSizeMake(64, 1, 1)];
                    [ce endEncoding];
                    [cb commit];
                    if (i == 49) last = [cb retain];
                }
            }
            [last waitUntilCompleted];
            [last release];
            getStats(&d1, &w1, &t1s);
            const uint32_t *u = (const uint32_t *)buf.contents;
            int bad = 0;
            for (int i = 0; i < 256; i++) if (u[i] != 50u) bad++;
            printf("[T3] Pipelined 50x Pure-CCS burst after RCS: bad=%d dDrains=%llu (expect == 0)\n",
                   bad, (unsigned long long)(d1 - d0));
            assert(bad == 0);
            assert((d1 - d0) == 0);
            [buf release];
        }

        [sev release]; [q1 release]; [q2 release];
        [rpHeavy release]; [cpCopy release]; [cpInc release]; [lib release];
        printf("ALL_V444_LIVE_GPU_TESTS_PASS\n");
    }
    return 0;
}
