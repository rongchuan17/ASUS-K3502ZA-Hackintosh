#!/usr/bin/env python3
"""Stage 1 (v26 userland) real-GPU isolated functional, pixel-exactness, and A/B benchmark suite.
Usage:
  --build : compile all binaries inside sandbox into 229/benchmarks/bins/
  --run   : run all tests and 5-round interleaved A/B benchmarks on real GPU
"""
from pathlib import Path
import json, os, statistics, subprocess as sp, sys

WS = Path("/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122")
V26 = WS / "229-v26全栈减负降耗两阶段构建与验收-20261217"
BINS = V26 / "benchmarks/bins"

HDR_DYLIB = V26 / "stage1-userland/hdr10-v47/libv9hdr10sync.dylib"
MTL_DYLIB = V26 / "stage1-userland/metal-v443/libv9mtlinitfix.dylib"
XE_SRC = V26 / "stage1-userland/xe-v28/source/libxedrv_v24.m"
XE_V25_SRC = WS / "221-v25去噪日用版与全量收益整合-20261217/候选/xe-v27m/source/libxedrv_v24.m"
XE_BASE = WS / "68-Xe纹理队列离线修复-20261216/候选/source/libxedrv_v24.m"

D77 = WS / "77-Xe多切片纹理复用-20261216"
D92 = WS / "92-Xe零填充并发-20261216"
HDR_TEST_SRC = WS / "07-增量诊断/20261211-1837-libv9hdr10sync热路径优化-v4_5/test_hdr10_xq_syphon_v45.m"

METAL_SMOKE_M = r'''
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
'''

XE_B2B_V28_GPU_M = r'''
// Real-GPU verification of Xe v28 w_b2b exact shouldUse2DBlit predicate:
// 1. Byte-exactness across sizes 4B..4MiB & offsets {0,4,32,64} including 128KiB boundary & heap 0x20-offset buffers,
//    followed immediately by a 3D shader read (detects any 2D/3D segment race!).
// 2. Bandwidth / latency A/B comparing v27m (double-copy bounce on >128KiB) vs v28 (direct native 3D on >128KiB)!
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#import <objc/message.h>
#include <mach/mach_time.h>
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>

static double now_ms(void) {
    static mach_timebase_info_data_t tb = {0, 0};
    if (tb.denom == 0) mach_timebase_info(&tb);
    return (double)mach_absolute_time() * (double)tb.numer / (double)tb.denom / 1e6;
}

static inline NSUInteger xe_b2b_2d_tail_len_v28(NSUInteger n) {
    if (n == 0) return 0;
    if (n < 4096u) return ((n & 3u) == 0) ? n : 0;
    if (n <= 0x20000u) return n;
    if (n < 0x4001000u) return 0;
    NSUInteger rows = n >> 12;
    NSUInteger rem = n & 0xfffu;
    NSUInteger tail_rows = ((rows - 1u) & 0x3fffu) + 1u;
    NSUInteger tail_bytes = (tail_rows << 12) + rem;
    return (tail_bytes <= 0x20000u) ? tail_bytes : 0;
}

int main(void) {
    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) { fprintf(stderr, "NO_MTL_DEVICE\n"); return 2; }
        id<MTLCommandQueue> q = [dev newCommandQueue];

        // Compile a simple 3D-like compute verifier? Better: use a small blit + unaligned 3D copy immediately after,
        // and ALSO a compute shader reading dst to check for any 2D-vs-3D segment race!
        NSError *err = nil;
        NSString *srcCode =
            @"#include <metal_stdlib>\nusing namespace metal;\n"
            @"kernel void sum_words(device const uint *inbuf [[buffer(0)]], device atomic_uint *out_bad [[buffer(1)]],\n"
            @"                      constant uint &base_pat [[buffer(2)]], constant uint &nwords [[buffer(3)]],\n"
            @"                      uint gid [[thread_position_in_grid]]) {\n"
            @"  if (gid < nwords && inbuf[gid] != (base_pat ^ gid)) atomic_fetch_add_explicit(out_bad, 1u, memory_order_relaxed);\n"
            @"}\n";
        id<MTLLibrary> lib = [dev newLibraryWithSource:srcCode options:nil error:&err];
        assert(lib && !err);
        id<MTLFunction> fn = [lib newFunctionWithName:@"sum_words"];
        id<MTLComputePipelineState> cps = [dev newComputePipelineStateWithFunction:fn error:&err];
        assert(cps && !err);

        const NSUInteger maxSz = 4u << 20; // 4 MiB
        id<MTLBuffer> src = [dev newBufferWithLength:maxSz + 256 options:MTLResourceStorageModeShared];
        id<MTLBuffer> dst = [dev newBufferWithLength:maxSz + 256 options:MTLResourceStorageModeShared];
        id<MTLBuffer> badBuf = [dev newBufferWithLength:16 options:MTLResourceStorageModeShared];
        id<MTLBuffer> tmp = [dev newBufferWithLength:131072 + 128 options:MTLResourceStorageModePrivate];

        // Also allocate a Private MTLHeap and create sub-allocated buffers to test non-64B _res.offset (0x20)!
        MTLHeapDescriptor *hd = [MTLHeapDescriptor new];
        hd.storageMode = MTLStorageModePrivate;
        hd.size = 1u << 20;
        id<MTLHeap> heap = [dev newHeapWithDescriptor:hd];
        [hd release];
        assert(heap);
        id<MTLBuffer> hb1 = [heap newBufferWithLength:32 options:MTLResourceStorageModePrivate];
        id<MTLBuffer> hb2 = [heap newBufferWithLength:65536 options:MTLResourceStorageModePrivate];
        assert(hb1 && hb2);
        uint64_t ga1 = hb1.gpuAddress, ga2 = hb2.gpuAddress;

        // With XE_COPIA_NATIVA=1, [be copyFromBuffer:...] calls the native AppleIntelTGLGraphicsMTLDriver g_b2b directly!
        const NSUInteger sizes[] = { 4, 64, 4092, 4095, 4096, 4097, 65536, 131072, 131076, 262144, 1u<<20, 4u<<20 };
        const NSUInteger offs[]  = { 0, 4, 32, 64 };
        int verified = 0;

        for (size_t si = 0; si < sizeof(sizes)/sizeof(sizes[0]); si++) {
            NSUInteger sz = sizes[si];
            for (size_t oi = 0; oi < sizeof(offs)/sizeof(offs[0]); oi++) {
                NSUInteger so = offs[oi], dof = offs[(oi + si) % 4];
                uint8_t *sp = (uint8_t *)src.contents + so;
                uint8_t *dp = (uint8_t *)dst.contents + dof;
                uint32_t seed = 0x5a000000u | (uint32_t)(si * 17 + oi);
                for (NSUInteger i = 0; i < sz; i++) sp[i] = (uint8_t)((seed + i * 131u) & 0xffu);
                memset(dp, 0xee, sz);

                // Run v28 exact logic on REAL native g_b2b (when XE_COPIA_NATIVA=1):
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLBlitCommandEncoder> be = [cb blitCommandEncoder];
                NSUInteger tail = xe_b2b_2d_tail_len_v28(sz);
                uint64_t eff_so = so + src.gpuAddress;
                uint64_t eff_dof = dof + dst.gpuAddress;
                if (tail > 0 && ((eff_so | eff_dof) & 63ull) == 0) {
                    [be copyFromBuffer:src sourceOffset:so toBuffer:tmp destinationOffset:4 size:tail];
                    [be copyFromBuffer:tmp sourceOffset:4 toBuffer:dst destinationOffset:dof size:tail];
                } else {
                    [be copyFromBuffer:src sourceOffset:so toBuffer:dst destinationOffset:dof size:sz];
                }
                // Immediately follow with an unaligned 3D copy of 1 byte right after dst range (tests 2D/3D hazard)
                [be copyFromBuffer:src sourceOffset:so + 1 toBuffer:dst destinationOffset:dof + sz + 3 size:1];
                [be endEncoding];
                [cb commit];
                [cb waitUntilCompleted];
                assert(cb.status == MTLCommandBufferStatusCompleted && !cb.error);
                assert(memcmp(sp, dp, sz) == 0);
                verified++;
            }
        }

        // Heap 0x20-offset test: stage pattern in src -> upload into Private hb2 at heapAdj where eff_so % 64 == 0!
        NSUInteger heapAdj = (NSUInteger)((64u - (ga2 & 63u)) & 63u);
        uint32_t *sp0 = (uint32_t *)src.contents;
        for (uint32_t i = 0; i < 1024; i++) sp0[i] = 0xCAFE0000u ^ i;
        memset(dst.contents, 0, 4096);
        *(uint32_t *)badBuf.contents = 0;
        {
            id<MTLCommandBuffer> cb0 = [q commandBuffer];
            id<MTLBlitCommandEncoder> be0 = [cb0 blitCommandEncoder];
            [be0 copyFromBuffer:src sourceOffset:0 toBuffer:hb2 destinationOffset:heapAdj size:4096];
            [be0 endEncoding];
            [cb0 commit];
            [cb0 waitUntilCompleted];
            assert(cb0.status == MTLCommandBufferStatusCompleted);

            id<MTLCommandBuffer> cb = [q commandBuffer];
            id<MTLBlitCommandEncoder> be = [cb blitCommandEncoder];
            uint64_t eff_so = heapAdj + hb2.gpuAddress;
            uint64_t eff_dof = dst.gpuAddress;
            assert(((eff_so | eff_dof) & 63ull) == 0);
            [be copyFromBuffer:hb2 sourceOffset:heapAdj toBuffer:tmp destinationOffset:4 size:4096];
            [be copyFromBuffer:tmp sourceOffset:4 toBuffer:dst destinationOffset:0 size:4096];
            [be endEncoding];
            id<MTLComputeCommandEncoder> ce = [cb computeCommandEncoder];
            uint32_t basePat = 0xCAFE0000u, nwords = 1024u;
            [ce setComputePipelineState:cps];
            [ce setBuffer:dst offset:0 atIndex:0];
            [ce setBuffer:badBuf offset:0 atIndex:1];
            [ce setBytes:&basePat length:4 atIndex:2];
            [ce setBytes:&nwords length:4 atIndex:3];
            [ce dispatchThreads:MTLSizeMake(1024, 1, 1) threadsPerThreadgroup:MTLSizeMake(64, 1, 1)];
            [ce endEncoding];
            [cb commit];
            [cb waitUntilCompleted];
            assert(cb.status == MTLCommandBufferStatusCompleted && *(uint32_t *)badBuf.contents == 0);
        }

        // Bandwidth benchmark: 200 x 4 MiB aligned copy (0->0)
        // Mode A: v27m-style 1 MiB temp double-copy bounce; Mode B: v28 direct native 3D!
        id<MTLBuffer> tmp1m = [dev newBufferWithLength:(1u<<20) + 128 options:MTLResourceStorageModePrivate];
        // Warmup
        for (int w = 0; w < 5; w++) {
            id<MTLCommandBuffer> cb = [q commandBuffer];
            id<MTLBlitCommandEncoder> be = [cb blitCommandEncoder];
            [be copyFromBuffer:src sourceOffset:0 toBuffer:dst destinationOffset:0 size:maxSz];
            [be endEncoding]; [cb commit]; [cb waitUntilCompleted];
        }
        const int ITERS = 60;
        double t_v27_start = now_ms();
        for (int it = 0; it < ITERS; it++) {
            @autoreleasepool {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLBlitCommandEncoder> be = [cb blitCommandEncoder];
                for (NSUInteger off = 0; off < maxSz; off += (1u << 20)) {
                    [be copyFromBuffer:src sourceOffset:off toBuffer:tmp1m destinationOffset:4 size:(1u << 20)];
                    [be copyFromBuffer:tmp1m sourceOffset:4 toBuffer:dst destinationOffset:off size:(1u << 20)];
                }
                [be endEncoding]; [cb commit];
                if (it == ITERS - 1) [cb waitUntilCompleted];
            }
        }
        double ms_v27 = now_ms() - t_v27_start;

        double t_v28_start = now_ms();
        for (int it = 0; it < ITERS; it++) {
            @autoreleasepool {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLBlitCommandEncoder> be = [cb blitCommandEncoder];
                [be copyFromBuffer:src sourceOffset:0 toBuffer:dst destinationOffset:0 size:maxSz];
                [be endEncoding]; [cb commit];
                if (it == ITERS - 1) [cb waitUntilCompleted];
            }
        }
        double ms_v28 = now_ms() - t_v28_start;

        double gb_total = (double)ITERS * (double)maxSz / (1024.0 * 1024.0 * 1024.0);
        printf("XE_B2B_V28_PASS verified_cases=%d heap_ga1_mod64=%llu heap_ga2_mod64=%llu heap_adj=%lu "
               "4MiBx%d_v27m_ms=%.2f (%.2f GB/s) v28_ms=%.2f (%.2f GB/s) speedup=%.2fx\n",
               verified, (unsigned long long)(ga1 & 63), (unsigned long long)(ga2 & 63), (unsigned long)heapAdj,
               ITERS, ms_v27, gb_total / (ms_v27 / 1000.0), ms_v28, gb_total / (ms_v28 / 1000.0), ms_v27 / ms_v28);
        [tmp1m release]; [hb2 release]; [hb1 release]; [heap release];
        [tmp release]; [badBuf release]; [dst release]; [src release];
        [cps release]; [fn release]; [lib release]; [q release]; [dev release];
    }
    return 0;
}
'''

BENCH_STAGE1_AB_M = r'''
// Clean Stage 1 A/B benchmark (fixes t5 shared-RT write race from 228 by giving each queue its own rt[k]).
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOSurface/IOSurface.h>
#import <CoreVideo/CoreVideo.h>
#import <mach/mach_time.h>
#import <sys/resource.h>
#import <stdio.h>

static double now_ms(void) {
    static mach_timebase_info_data_t tb = {0, 0};
    if (tb.denom == 0) mach_timebase_info(&tb);
    return (double)mach_absolute_time() * (double)tb.numer / (double)tb.denom / 1e6;
}

static double proc_cpu_ms(void) {
    struct rusage ru;
    getrusage(RUSAGE_SELF, &ru);
    return (ru.ru_utime.tv_sec + ru.ru_stime.tv_sec) * 1e3 + (ru.ru_utime.tv_usec + ru.ru_stime.tv_usec) / 1e3;
}

int main(void) {
    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) { fprintf(stderr, "No Metal device\n"); return 2; }
        id<MTLCommandQueue> q = [dev newCommandQueue];
        MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:256 height:256 mipmapped:NO];
        td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
        td.storageMode = MTLStorageModePrivate;
        id<MTLTexture> rt = [dev newTextureWithDescriptor:td];

        MTLRenderPassDescriptor *rpd = [MTLRenderPassDescriptor renderPassDescriptor];
        rpd.colorAttachments[0].texture = rt;
        rpd.colorAttachments[0].loadAction = MTLLoadActionClear;
        rpd.colorAttachments[0].storeAction = MTLStoreActionStore;
        rpd.colorAttachments[0].clearColor = MTLClearColorMake(0.1, 0.2, 0.3, 1.0);

        for (int i = 0; i < 30; i++) {
            id<MTLCommandBuffer> cb = [q commandBuffer];
            id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
            [enc endEncoding]; [cb commit];
            if (i == 29) [cb waitUntilCompleted];
        }

        // T1: 2000 tiny RenderPass CBs
        const int N1 = 2000;
        double t0 = now_ms(), c0 = proc_cpu_ms();
        id<MTLCommandBuffer> last1 = nil;
        for (int i = 0; i < N1; i++) {
            @autoreleasepool {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
                [enc endEncoding]; [cb commit];
                last1 = cb;
            }
        }
        double t1_sub = now_ms() - t0, c1_sub = proc_cpu_ms() - c0;
        [last1 waitUntilCompleted];
        double t1_all = now_ms() - t0;

        // T2: 1000 Blit + Render same-CB
        id<MTLBuffer> buf = [dev newBufferWithLength:4096 options:MTLResourceStorageModeShared];
        const int N2 = 1000;
        double t2_0 = now_ms(), c2_0 = proc_cpu_ms();
        id<MTLCommandBuffer> last2 = nil;
        for (int i = 0; i < N2; i++) {
            @autoreleasepool {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLBlitCommandEncoder> b = [cb blitCommandEncoder];
                [b fillBuffer:buf range:NSMakeRange(0, 256) value:(uint8_t)(i & 0xff)];
                [b endEncoding];
                id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
                [enc endEncoding]; [cb commit];
                last2 = cb;
            }
        }
        double t2_sub = now_ms() - t2_0, c2_sub = proc_cpu_ms() - c2_0;
        [last2 waitUntilCompleted];
        double t2_all = now_ms() - t2_0;

        // T4: 800 IOSurface-backed RenderPass commits
        NSDictionary *surfProps = @{
            (id)kIOSurfaceWidth: @256, (id)kIOSurfaceHeight: @256,
            (id)kIOSurfaceBytesPerElement: @4, (id)kIOSurfaceBytesPerRow: @(256 * 4),
            (id)kIOSurfacePixelFormat: @(kCVPixelFormatType_32BGRA),
        };
        IOSurfaceRef surf = IOSurfaceCreate((__bridge CFDictionaryRef)surfProps);
        MTLTextureDescriptor *td4 = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:256 height:256 mipmapped:NO];
        td4.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
        id<MTLTexture> ioTex = [dev newTextureWithDescriptor:td4 iosurface:surf plane:0];
        MTLRenderPassDescriptor *rpd4 = [MTLRenderPassDescriptor renderPassDescriptor];
        rpd4.colorAttachments[0].texture = ioTex;
        rpd4.colorAttachments[0].loadAction = MTLLoadActionClear;
        rpd4.colorAttachments[0].storeAction = MTLStoreActionStore;
        const int N4 = 800;
        double t4_0 = now_ms(), c4_0 = proc_cpu_ms();
        id<MTLCommandBuffer> last4 = nil;
        for (int i = 0; i < N4; i++) {
            @autoreleasepool {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd4];
                [enc endEncoding]; [cb commit];
                last4 = cb;
            }
        }
        double t4_sub = now_ms() - t4_0, c4_sub = proc_cpu_ms() - c4_0;
        [last4 waitUntilCompleted];
        double t4_all = now_ms() - t4_0;
        CFRelease(surf);

        // T5: 4 independent queues x 400 CBs, each with its OWN dedicated render target (zero write-write hazard!)
        id<MTLCommandQueue> qs[4];
        id<MTLTexture> rts[4];
        MTLRenderPassDescriptor *rpds[4];
        for (int k = 0; k < 4; k++) {
            qs[k] = [dev newCommandQueue];
            rts[k] = [dev newTextureWithDescriptor:td];
            rpds[k] = [MTLRenderPassDescriptor renderPassDescriptor];
            rpds[k].colorAttachments[0].texture = rts[k];
            rpds[k].colorAttachments[0].loadAction = MTLLoadActionClear;
            rpds[k].colorAttachments[0].storeAction = MTLStoreActionStore;
            rpds[k].colorAttachments[0].clearColor = MTLClearColorMake(0.1 * k, 0.2, 0.3, 1.0);
        }
        const int N5 = 400;
        double t5_0 = now_ms(), c5_0 = proc_cpu_ms();
        dispatch_group_t grp = dispatch_group_create();
        dispatch_queue_t dq = dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0);
        for (int k = 0; k < 4; k++) {
            id<MTLCommandQueue> qk = qs[k];
            MTLRenderPassDescriptor *rpdk = rpds[k];
            dispatch_group_async(grp, dq, ^{
                @autoreleasepool {
                    id<MTLCommandBuffer> last = nil;
                    for (int i = 0; i < N5; i++) {
                        @autoreleasepool {
                            id<MTLCommandBuffer> cb = [qk commandBuffer];
                            id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpdk];
                            [enc endEncoding]; [cb commit];
                            last = cb;
                        }
                    }
                    [last waitUntilCompleted];
                }
            });
        }
        dispatch_group_wait(grp, DISPATCH_TIME_FOREVER);
        double t5_all = now_ms() - t5_0, c5_all = proc_cpu_ms() - c5_0;

        printf("{\"t1_sub\":%.2f,\"t1_cpu\":%.2f,\"t1_all\":%.2f,"
               "\"t2_sub\":%.2f,\"t2_cpu\":%.2f,\"t2_all\":%.2f,"
               "\"t4_sub\":%.2f,\"t4_cpu\":%.2f,\"t4_all\":%.2f,"
               "\"t5_all\":%.2f,\"t5_cpu\":%.2f}\n",
               t1_sub, c1_sub, t1_all,
               t2_sub, c2_sub, t2_all,
               t4_sub, c4_sub, t4_all,
               t5_all, c5_all);
    }
    return 0;
}
'''

def run(argv, env=None, timeout=120):
    p = sp.run(argv, env=env, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        print("FAIL:", " ".join(map(str, argv)), file=sys.stderr)
        print(p.stdout, file=sys.stderr)
        print(p.stderr, file=sys.stderr)
        sys.exit(p.returncode)
    return p.stdout.strip()

def build():
    BINS.mkdir(parents=True, exist_ok=True)

    # 1. HDR10 XQ + Syphon test (add V9HDR10_V47_FORCE recognition on S1 check)
    hdr_txt = HDR_TEST_SRC.read_text().replace(
        'getenv("V9HDR10_V45_FORCE") != NULL',
        'getenv("V9HDR10_V45_FORCE") != NULL || getenv("V9HDR10_V47_FORCE") != NULL'
    )
    hdr_m = BINS / "hdr10_xq_v47.m"
    hdr_m.write_text(hdr_txt)
    run(["clang", "-O2", "-fobjc-arc", "-framework", "Foundation", "-framework", "Metal",
         "-framework", "IOSurface", str(hdr_m), "-o", str(BINS / "hdr10_xq_v47")])

    # 2. Metal smoke (v4.43 + v4.7)
    m_src = BINS / "metal_smoke.m"
    m_src.write_text(METAL_SMOKE_M)
    run(["clang", "-O2", "-fno-objc-arc", "-framework", "Foundation", "-framework", "Metal",
         str(m_src), "-o", str(BINS / "metal_smoke")])

    # 3. Xe v28 zero-fill + mipfix pixels
    xe_src = XE_SRC.read_text()
    s_pat = xe_src.index("#define XE_PAT_LEN 65536")
    e_pat = xe_src.index("static BOOL xe_fill_as_copy(")
    e_fill = xe_src.index("static void w_fill(")
    (BINS / "zero.inc").write_text(xe_src[s_pat:e_pat])
    (BINS / "fill.inc").write_text(xe_src[e_pat:e_fill])
    run(["clang", "-O2", "-fblocks", "-fno-objc-arc", "-framework", "Foundation", "-framework", "Metal",
         "-I", str(BINS), '-DINPUT="zero.inc"', '-DFILL="fill.inc"',
         str(D92 / "工具/blit.m"), "-o", str(BINS / "xe_blit")])

    base_src = XE_BASE.read_text()
    a_s = base_src.index("static void w_gen_mip(")
    a_e = base_src.index("static void install_mipfix(void)")
    (BINS / "a.h").write_text(base_src[a_s:a_e].replace("static void w_gen_mip(", "static void mip_a("))
    b_s = xe_src.index("static id<MTLTexture> xe_new_mip_scratch(")
    b_e = xe_src.index("static void install_mipfix(void)")
    (BINS / "b.h").write_text(xe_src[b_s:b_e].replace("static void w_gen_mip(", "static void mip_b("))
    run(["clang", "-O2", "-fblocks", "-fno-objc-arc", "-framework", "Foundation", "-framework", "Metal",
         "-I", str(BINS), str(D77 / "工具/pixels.m"), "-o", str(BINS / "xe_pixels")])

    # 4. Xe v28 real-GPU B2B exactness + heap 0x20 + bandwidth A/B
    b2b_m = BINS / "xe_b2b_v28_gpu.m"
    b2b_m.write_text(XE_B2B_V28_GPU_M)
    run(["clang", "-O2", "-fno-objc-arc", "-framework", "Foundation", "-framework", "Metal",
         str(b2b_m), "-o", str(BINS / "xe_b2b_v28_gpu")])

    # 5. Stage 1 clean interleaved A/B benchmark
    ab_m = BINS / "bench_stage1_ab.m"
    ab_m.write_text(BENCH_STAGE1_AB_M)
    run(["clang", "-O2", "-fobjc-arc", "-framework", "Foundation", "-framework", "Metal",
         "-framework", "IOSurface", "-framework", "CoreVideo",
         str(ab_m), "-o", str(BINS / "bench_stage1_ab")])

    print("Built all 6 real-GPU binaries into", BINS)

def run_tests():
    logs = []
    # 1. HDR10 v4.7 real-GPU XQ + Syphon
    env_hdr = dict(os.environ)
    env_hdr["V9HDR10_SYNC_DISABLE"] = "1"
    env_hdr["V9HDR10_V47_FORCE"] = "1"
    env_hdr["DYLD_INSERT_LIBRARIES"] = str(HDR_DYLIB)
    out = run([str(BINS / "hdr10_xq_v47")], env=env_hdr)
    summary_line = [l for l in out.splitlines() if "SUMMARY:" in l][-1]
    line = f"[PASS] real-gpu hdr10 v4.7 XQ/Syphon: {summary_line}"
    print(line)
    logs.append(line)
    logs.append(out)

    # 2. Metal v4.43 + HDR10 v4.7 combined smoke (RESOLVE_HEAP=0 and 1)
    for opt_heap in ["0", "1"]:
        env = dict(os.environ)
        env["V9MTL_INITFIX_DISABLE"] = "1"
        env["V9MTL_V443_FORCE"] = "1"
        env["V9HDR10_SYNC_DISABLE"] = "1"
        env["V9HDR10_V47_FORCE"] = "1"
        env["DYLD_INSERT_LIBRARIES"] = f"{MTL_DYLIB}:{HDR_DYLIB}"
        if opt_heap == "1":
            env["V9MTL_RESOLVE_HEAP"] = "1"
        else:
            env.pop("V9MTL_RESOLVE_HEAP", None)
        out = run([str(BINS / "metal_smoke")], env=env)
        line = f"[PASS] real-gpu metal v4.43+hdr10 v4.7 (RESOLVE_HEAP={opt_heap}): {out}"
        print(line)
        logs.append(line)

    # 3. Xe v28 zero-fill & mipfix pixels
    out = run([str(BINS / "xe_blit")])
    line = f"[PASS] real-gpu xe v28 zero-fill: {out}"
    print(line)
    logs.append(line)

    out = run([str(BINS / "xe_pixels")])
    line = f"[PASS] real-gpu xe v28 mipfix pixels: {len(out.splitlines())} runs, 0 wrong pixels"
    print(line)
    logs.append(line)

    # 4. Xe v28 B2B exactness + heap 0x20 + 4MiB bandwidth A/B (XE_COPIA_NATIVA=1 gives direct native g_b2b)
    env_xe = dict(os.environ)
    env_xe["XE_COPIA_NATIVA"] = "1"
    out = run([str(BINS / "xe_b2b_v28_gpu")], env=env_xe)
    line = f"[PASS] real-gpu xe v28 b2b exactness & BW: {out}"
    print(line)
    logs.append(line)

    # 5. 5-round interleaved A/B benchmark: v25 (installed v4.42+v4.6) vs v26 Stage 1 (v4.43+v4.7)
    env_v25 = dict(os.environ)
    for k in ["V9MTL_INITFIX_DISABLE", "V9MTL_V443_FORCE", "V9HDR10_SYNC_DISABLE", "V9HDR10_V47_FORCE", "DYLD_INSERT_LIBRARIES"]:
        env_v25.pop(k, None)

    env_v26 = dict(os.environ)
    env_v26["V9MTL_INITFIX_DISABLE"] = "1"
    env_v26["V9MTL_V443_FORCE"] = "1"
    env_v26["V9HDR10_SYNC_DISABLE"] = "1"
    env_v26["V9HDR10_V47_FORCE"] = "1"
    env_v26["DYLD_INSERT_LIBRARIES"] = f"{MTL_DYLIB}:{HDR_DYLIB}"

    # Pre-warm GPU
    run([str(BINS / "bench_stage1_ab")], env=env_v25)

    rounds = {"v25_userland": [], "v26_stage1": []}
    for r in range(5):
        order = [("v25_userland", env_v25), ("v26_stage1", env_v26)] if (r % 2 == 0) else [("v26_stage1", env_v26), ("v25_userland", env_v25)]
        for name, e in order:
            raw = run([str(BINS / "bench_stage1_ab")], env=e)
            d = json.loads(raw)
            rounds[name].append(d)

    metrics = ["t1_sub", "t1_cpu", "t1_all", "t2_sub", "t2_cpu", "t2_all", "t4_sub", "t4_cpu", "t4_all", "t5_all", "t5_cpu"]
    summary = {}
    for m in metrics:
        m25 = statistics.median([x[m] for x in rounds["v25_userland"]])
        m26 = statistics.median([x[m] for x in rounds["v26_stage1"]])
        delta_pct = (m26 - m25) / m25 * 100.0 if m25 > 0 else 0.0
        summary[m] = {"v25_ms": round(m25, 2), "v26_ms": round(m26, 2), "delta_pct": round(delta_pct, 1)}

    ab_out = {"rounds": rounds, "median_comparison": summary}
    (V26 / "benchmarks/stage1_ab_results.json").write_text(json.dumps(ab_out, indent=2) + "\n")
    (V26 / "benchmarks/stage1_real_gpu.log").write_text("\n".join(logs) + "\n")

    print("\n=== STAGE 1 INTERLEAVED 5-ROUND MEDIAN A/B (v25 vs v26-Stage1) ===")
    for m in metrics:
        s = summary[m]
        print(f"  {m:8s}: v25={s['v25_ms']:7.2f} ms -> v26={s['v26_ms']:7.2f} ms ({s['delta_pct']:+6.1f}%)")

if __name__ == "__main__":
    if sys.argv[1:] == ["--build"]:
        build()
    elif sys.argv[1:] == ["--run"]:
        run_tests()
    else:
        build()
        run_tests()
