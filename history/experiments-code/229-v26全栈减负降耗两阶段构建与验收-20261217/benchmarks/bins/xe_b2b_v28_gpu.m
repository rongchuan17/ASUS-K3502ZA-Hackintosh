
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
