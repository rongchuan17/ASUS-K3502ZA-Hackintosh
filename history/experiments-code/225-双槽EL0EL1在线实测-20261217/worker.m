#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <time.h>

static uint64_t now_ns(void) { return clock_gettime_nsec_np(CLOCK_UPTIME_RAW); }

static int cmp_u64(const void *a, const void *b) {
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return (x > y) - (x < y);
}

int main(int argc, char **argv) {
    @autoreleasepool {
        double secs = (argc > 1) ? atof(argv[1]) : 4.5;
        int wid = (argc > 2) ? atoi(argv[2]) : 0;
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) { fprintf(stderr, "NO_MTL_DEVICE\n"); return 2; }
        id<MTLCommandQueue> qR = [dev newCommandQueue];
        id<MTLCommandQueue> qC = [dev newCommandQueue];
        assert(qR && qC);

        NSString *src =
            @"#include <metal_stdlib>\nusing namespace metal;\n"
            @"struct VOut { float4 pos [[position]]; float4 col; };\n"
            @"vertex VOut vs(uint vid [[vertex_id]], constant uint &seed [[buffer(0)]]) {\n"
            @"  float2 p[3] = { float2(-1,-1), float2(3,-1), float2(-1,3) };\n"
            @"  VOut o; o.pos = float4(p[vid], 0, 1);\n"
            @"  o.col = float4(float((seed*17u)&255u)/255.0, float((seed*53u)&255u)/255.0, 0.5, 1.0);\n"
            @"  return o;\n"
            @"}\n"
            @"fragment float4 fs(VOut in [[stage_in]], constant uint &seed [[buffer(0)]]) {\n"
            @"  float s = 0.0;\n"
            @"  for (uint i = 0; i < 48; i++) s += sin(in.pos.x * 0.01 + float(i + (seed & 7u)));\n"
            @"  return float4(in.col.rg, fract(abs(s) * 0.1), 1.0);\n"
            @"}\n"
            @"kernel void cs(device uint *buf [[buffer(0)]], constant uint &seed [[buffer(1)]], uint gid [[thread_position_in_grid]]) {\n"
            @"  uint v = gid ^ seed;\n"
            @"  for (uint i = 0; i < 64; i++) v = v * 1664525u + 1013904223u;\n"
            @"  buf[gid] = v;\n"
            @"}\n";
        NSError *err = nil;
        id<MTLLibrary> lib = [dev newLibraryWithSource:src options:nil error:&err];
        assert(lib && !err);

        MTLRenderPipelineDescriptor *rpd = [MTLRenderPipelineDescriptor new];
        rpd.vertexFunction = [lib newFunctionWithName:@"vs"];
        rpd.fragmentFunction = [lib newFunctionWithName:@"fs"];
        rpd.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
        id<MTLRenderPipelineState> rps = [dev newRenderPipelineStateWithDescriptor:rpd error:&err];
        assert(rps && !err);
        [rpd.vertexFunction release]; [rpd.fragmentFunction release]; [rpd release];

        id<MTLFunction> cf = [lib newFunctionWithName:@"cs"];
        id<MTLComputePipelineState> cps = [dev newComputePipelineStateWithFunction:cf error:&err];
        assert(cps && !err);
        [cf release];

        MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:512 height:512 mipmapped:NO];
        td.storageMode = MTLStorageModePrivate;
        td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
        id<MTLTexture> tex = [dev newTextureWithDescriptor:td];
        id<MTLBuffer> cbuf = [dev newBufferWithLength:4096 * 4 options:MTLResourceStorageModeShared];
        id<MTLBuffer> bbuf = [dev newBufferWithLength:65536 options:MTLResourceStorageModeShared];
        assert(tex && cbuf && bbuf);

        const size_t cap = 32768;
        uint64_t *lats = calloc(cap, sizeof(uint64_t));
        size_t n_ok = 0, n_err = 0;
        uint64_t t_end = now_ns() + (uint64_t)(secs * 1e9);
        uint32_t iter = 0;

        while (now_ns() < t_end && n_ok < cap) {
            @autoreleasepool {
                uint32_t seed = (uint32_t)(wid * 100000u + iter);
                uint64_t t0 = now_ns();

                id<MTLCommandBuffer> cb = [qR commandBuffer];
                MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                rp.colorAttachments[0].texture = tex;
                rp.colorAttachments[0].loadAction = MTLLoadActionClear;
                rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                rp.colorAttachments[0].clearColor = MTLClearColorMake(0.1, 0.2, 0.3, 1.0);
                id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
                [re setRenderPipelineState:rps];
                [re setVertexBytes:&seed length:sizeof(seed) atIndex:0];
                [re setFragmentBytes:&seed length:sizeof(seed) atIndex:0];
                [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                [re endEncoding];

                id<MTLBlitCommandEncoder> be = [cb blitCommandEncoder];
                [be fillBuffer:bbuf range:NSMakeRange(0, 65536) value:(uint8_t)(iter & 0xff)];
                [be endEncoding];

                // Every 4th iteration submit an independent CCS compute buffer concurrently
                id<MTLCommandBuffer> cbC = nil;
                if ((iter & 3u) == 0u) {
                    cbC = [qC commandBuffer];
                    id<MTLComputeCommandEncoder> ce = [cbC computeCommandEncoder];
                    [ce setComputePipelineState:cps];
                    [ce setBuffer:cbuf offset:0 atIndex:0];
                    [ce setBytes:&seed length:sizeof(seed) atIndex:1];
                    [ce dispatchThreads:MTLSizeMake(4096, 1, 1) threadsPerThreadgroup:MTLSizeMake(64, 1, 1)];
                    [ce endEncoding];
                    [cbC commit];
                }

                [cb commit];
                [cb waitUntilCompleted];
                if (cbC) [cbC waitUntilCompleted];
                uint64_t dt = now_ns() - t0;

                if (cb.status == MTLCommandBufferStatusCompleted && !cb.error &&
                    (!cbC || (cbC.status == MTLCommandBufferStatusCompleted && !cbC.error))) {
                    lats[n_ok++] = dt;
                } else {
                    n_err++;
                    fprintf(stderr, "worker %d iter %u ERROR r_status=%lu r_err=%s\n",
                            wid, iter, (unsigned long)cb.status,
                            cb.error ? cb.error.localizedDescription.UTF8String : "none");
                    break;
                }
                iter++;
            }
        }

        double p50 = 0, p95 = 0, p99 = 0, pmax = 0;
        if (n_ok > 0) {
            qsort(lats, n_ok, sizeof(uint64_t), cmp_u64);
            p50 = lats[n_ok / 2] / 1e6;
            p95 = lats[(size_t)(n_ok * 95 / 100)] / 1e6;
            p99 = lats[(size_t)(n_ok * 99 / 100)] / 1e6;
            pmax = lats[n_ok - 1] / 1e6;
        }
        printf("{\"worker\":%d,\"ok\":%zu,\"err\":%zu,\"p50_ms\":%.3f,\"p95_ms\":%.3f,\"p99_ms\":%.3f,\"max_ms\":%.3f}\n",
               wid, n_ok, n_err, p50, p95, p99, pmax);
        free(lats);
        [bbuf release]; [cbuf release]; [tex release];
        [cps release]; [rps release]; [lib release]; [qC release]; [qR release]; [dev release];
        return n_err ? 1 : 0;
    }
}
