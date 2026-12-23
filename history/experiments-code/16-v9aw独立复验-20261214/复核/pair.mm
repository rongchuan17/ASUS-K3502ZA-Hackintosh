// Comprehensive multi-engine GPU stress & correctness suite for ASUS K3502ZA v19 (v9ak).
// Exercises:
//   Part 1: Sustained BCS <-> RCS cross-engine semaphore & IOSurface paging + non-64B-pitch blit torture
//   Part 2: 8-queue + multi-process bursty RCS contention (probes single-EL / TOCTOU EL1 race)
//   Part 3: Heavy Compute (CCS/RCS) + 4x MSAA + Depth + rapid resource churn
//   Part 4: VideoToolbox HW H.264 encode/decode (VDBOX/VEBOX) + CVMetalTextureCache interop under RCS load
//   Part 5: OpenGL 4.1 Core Profile + Core Image (CIContext) + IOSurface interop
//   Part 6: 120 Hz CVDisplayLink cadence under simultaneous RCS + BCS + Compute saturation
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <CoreVideo/CoreVideo.h>
#import <CoreImage/CoreImage.h>
#import <IOSurface/IOSurface.h>
#import <VideoToolbox/VideoToolbox.h>
#import <OpenGL/OpenGL.h>
#import <OpenGL/gl3.h>
#import <dispatch/dispatch.h>
#import <mach/mach_time.h>
#import <atomic>
#import <vector>
#import <algorithm>
#import <cmath>
#import <cstdio>
#import <cstring>


#include <dlfcn.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
static void *v411_handle() {
    const char *sp = getenv("V9MTL_STATS_PATH");
    if (sp && sp[0]) {
        void *h = dlopen(sp, RTLD_NOLOAD | RTLD_LAZY);
        if (h) return h;
    }
    return RTLD_DEFAULT;
}
static void extra_stats() {
    void *h = v411_handle();
    auto f = (void(*)(uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*))dlsym(h, "v9mtlinitfix_get_v49_stats");
    if (!f) { fprintf(stderr, "missing v9mtlinitfix_get_v49_stats\n"); exit(65); }
    uint64_t a=0,b=0,c=0,d=0,e=0; f(&a,&b,&c,&d,&e);
    printf("V49 redundant=%llu dep_throttle=%llu critical_bypass=%llu mq_waits=%llu mq_timeouts=%llu\n", a,b,c,d,e);
    auto f413 = (void(*)(uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*))dlsym(h, "v9mtlinitfix_get_v413_stats");
    if(!f413) exit(66);
    uint64_t bk=0,wm=0;
    f413(&bk,&wm,NULL,NULL,NULL,NULL,NULL);
    printf("V413 backoffs=%llu wait_max_ns=%llu\n",bk,wm);
    auto f411 = (void(*)(uint64_t*,uint64_t*))dlsym(h, "v9mtlinitfix_get_v411_stats");
    if (f411) {
        uint64_t ov=0, swa=0; f411(&ov, &swa);
        printf("V411 overflow_retained=%llu spurious_wakes_avoided=%llu\n", ov, swa);
    }
}

static double nowMs() {
    static mach_timebase_info_data_t tb = {0, 0};
    if (tb.denom == 0) mach_timebase_info(&tb);
    return (double)mach_absolute_time() * tb.numer / tb.denom / 1e6;
}

static NSString *const kShaderSrc = @R"(
#include <metal_stdlib>
using namespace metal;

struct VertexOut {
    float4 pos [[position]];
    float2 uv;
};

vertex VertexOut vs_quad(uint vid [[vertex_id]]) {
    const float2 p[3] = { float2(-1,-1), float2(3,-1), float2(-1,3) };
    VertexOut o;
    o.pos = float4(p[vid], 0.5, 1.0);
    o.uv = p[vid] * 0.5 + 0.5;
    return o;
}

fragment float4 fs_heavy(VertexOut in [[stage_in]], constant uint &seed [[buffer(0)]]) {
    float2 z = in.uv * 2.0 - 1.0;
    float acc = 0.0;
    for (int i = 0; i < 48; ++i) {
        z = float2(z.x * z.x - z.y * z.y + 0.285, 2.0 * z.x * z.y + 0.01);
        acc += sin(dot(z, z) + float(seed + i) * 0.01);
    }
    uint s = seed & 255u;
    return float4(float(s) / 255.0, float((s * 3u + 17u) & 255u) / 255.0, fract(acc), 1.0);
}

fragment float4 fs_solid(VertexOut in [[stage_in]], constant uint &seed [[buffer(0)]]) {
    uint s = seed & 255u;
    return float4(float(s) / 255.0, float((s ^ 0x5Au) & 255u) / 255.0, float((s + 77u) & 255u) / 255.0, 1.0);
}

kernel void cs_reduce(device const uint *inBuf [[buffer(0)]],
                      device uint *outBuf [[buffer(1)]],
                      constant uint &seed [[buffer(2)]],
                      uint gid [[thread_position_in_grid]]) {
    uint v = inBuf[gid] ^ (seed * 2654435761u);
    for (int i = 0; i < 32; ++i) {
        v = (v * 1664525u + 1013904223u) ^ (v >> 13);
    }
    outBuf[gid] = v;
}

kernel void cs_fill_r8(texture2d<float, access::write> tex [[texture(0)]],
                       constant uint &seed [[buffer(0)]],
                       uint2 gid [[thread_position_in_grid]]) {
    if (gid.x >= tex.get_width() || gid.y >= tex.get_height()) return;
    uint val = (gid.x + gid.y * 3u + seed) & 255u;
    tex.write(float4(float(val) / 255.0, 0, 0, 1), gid);
}
)";

static id<MTLRenderPipelineState> makeRenderPSO(id<MTLDevice> dev, id<MTLLibrary> lib,
                                                NSString *fragName, MTLPixelFormat pf,
                                                NSUInteger samples, MTLPixelFormat depthPf) {
    MTLRenderPipelineDescriptor *d = [MTLRenderPipelineDescriptor new];
    d.vertexFunction = [lib newFunctionWithName:@"vs_quad"];
    d.fragmentFunction = [lib newFunctionWithName:fragName];
    d.colorAttachments[0].pixelFormat = pf;
    d.rasterSampleCount = samples;
    if (depthPf != MTLPixelFormatInvalid) d.depthAttachmentPixelFormat = depthPf;
    NSError *err = nil;
    id<MTLRenderPipelineState> pso = [dev newRenderPipelineStateWithDescriptor:d error:&err];
    if (!pso) fprintf(stderr, "PSO error (%s): %s\n", fragName.UTF8String, err.localizedDescription.UTF8String);
    return pso;
}

static IOSurfaceRef makeIOSurface(int w, int h, int bpp, uint32_t pixFmt, int bytesPerRow) {
    NSDictionary *props = @{
        (id)kIOSurfaceWidth: @(w),
        (id)kIOSurfaceHeight: @(h),
        (id)kIOSurfaceBytesPerElement: @(bpp),
        (id)kIOSurfaceBytesPerRow: @(bytesPerRow),
        (id)kIOSurfacePixelFormat: @(pixFmt),
    };
    return IOSurfaceCreate((__bridge CFDictionaryRef)props);
}

// Helper worker mode for multi-process RCS contention
static int runWorkerMode(id<MTLDevice> dev, id<MTLLibrary> lib, double durationSec) {
    id<MTLRenderPipelineState> pso = makeRenderPSO(dev, lib, @"fs_heavy", MTLPixelFormatBGRA8Unorm, 1, MTLPixelFormatInvalid);
    id<MTLCommandQueue> q[4];
    id<MTLTexture> tex[4];
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:512 height:512 mipmapped:NO];
    td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    td.storageMode = MTLStorageModePrivate;
    for (int i = 0; i < 4; ++i) {
        q[i] = [dev newCommandQueue];
        tex[i] = [dev newTextureWithDescriptor:td];
    }
    std::atomic<bool> stop{false};
    std::atomic<uint64_t> frames{0};
    auto *stopPtr = &stop;
    auto *framesPtr = &frames;
    dispatch_group_t grp = dispatch_group_create();
    for (int i = 0; i < 4; ++i) {
        id<MTLCommandQueue> qi = q[i];
        id<MTLTexture> ti = tex[i];
        dispatch_group_async(grp, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            uint32_t seed = (uint32_t)(i * 1000 + 1);
            while (!stopPtr->load(std::memory_order_relaxed)) {
                @autoreleasepool {
                    id<MTLCommandBuffer> cb = [qi commandBuffer];
                    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp.colorAttachments[0].texture = ti;
                    rp.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                    rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rp];
                    [enc setRenderPipelineState:pso];
                    [enc setFragmentBytes:&seed length:sizeof(seed) atIndex:0];
                    [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [enc endEncoding];
                    [cb commit];
                    if ((seed & 3u) == 0u) [cb waitUntilCompleted];
                    seed++;
                    framesPtr->fetch_add(1, std::memory_order_relaxed);
                }
            }
            id<MTLCommandBuffer> sync = [qi commandBuffer];
            [sync commit];
            [sync waitUntilCompleted];
        });
    }
    usleep((useconds_t)(durationSec * 1e6));
    stop.store(true, std::memory_order_relaxed);
    dispatch_group_wait(grp, DISPATCH_TIME_FOREVER);
    printf("WORKER_DONE frames=%llu\n", (unsigned long long)frames.load());
    return 0;
}

// Part 1: Sustained BCS <-> RCS Cross-Engine Semaphore + IOSurface + Non-64B Pitch Blit Torture
static int runPart2(int count, id<MTLDevice> dev, id<MTLLibrary> lib, double durationSec) {
    id<MTLRenderPipelineState> psoHeavy = makeRenderPSO(dev, lib, @"fs_heavy", MTLPixelFormatBGRA8Unorm, 1, MTLPixelFormatInvalid);
    id<MTLRenderPipelineState> psoSolid = makeRenderPSO(dev, lib, @"fs_solid", MTLPixelFormatBGRA8Unorm, 1, MTLPixelFormatInvalid);

    constexpr int kQueues = 8;
    id<MTLCommandQueue> queues[kQueues];
    id<MTLTexture> texs[kQueues];
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:512 height:512 mipmapped:NO];
    td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    td.storageMode = MTLStorageModePrivate;
    for (int i = 0; i < count; ++i) {
        queues[i] = [dev newCommandQueue];
        texs[i] = [dev newTextureWithDescriptor:td];
    }

    std::atomic<bool> stop{false};
    std::atomic<uint64_t> totalSubmits{0};
    std::atomic<uint64_t> errors{0};
    auto *stopPtr = &stop;
    auto *totalSubmitsPtr = &totalSubmits;
    auto *errorsPtr = &errors;
    std::vector<double> fgLat;
    fgLat.reserve(10000);
    dispatch_group_t grp = dispatch_group_create();

    // 7 bursty background queues
    for (int i = 1; i < count; ++i) {
        id<MTLCommandQueue> qi = queues[i];
        id<MTLTexture> ti = texs[i];
        dispatch_group_async(grp, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            uint32_t s = (uint32_t)(i * 777);
            while (!stopPtr->load(std::memory_order_relaxed)) {
                @autoreleasepool {
                    // Burst of 3 tiny submits then brief 200us gap -> repeatedly hits empty-channel wakeups!
                    id<MTLCommandBuffer> last = nil;
                    for (int b = 0; b < 3; ++b) {
                        id<MTLCommandBuffer> cb = [qi commandBuffer];
                        MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                        rp.colorAttachments[0].texture = ti;
                        rp.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                        rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                        id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rp];
                        [enc setRenderPipelineState:(b == 0 ? psoHeavy : psoSolid)];
                        [enc setFragmentBytes:&s length:sizeof(s) atIndex:0];
                        [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                        [enc endEncoding];
                        [cb commit];
                        last = cb;
                        s++;
                        totalSubmitsPtr->fetch_add(1, std::memory_order_relaxed);
                    }
                    [last waitUntilCompleted];
                    if (last.error) errorsPtr->fetch_add(1, std::memory_order_relaxed);
                    if ((s & 7u) == 0u) usleep(150);
                }
            }
        });
    }

    // Foreground measured queue (queue 0)
    struct Sample {double a,b,c,d,e,f;}; std::vector<Sample> samples; samples.reserve(50000); double tStart=nowMs();
    uint32_t fgSeed = 1;
    while ((nowMs() - tStart) < durationSec * 1000.0) {
        @autoreleasepool {
            double f0 = nowMs();
            id<MTLCommandBuffer> cb = [queues[0] commandBuffer];
            MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
            rp.colorAttachments[0].texture = texs[0];
            rp.colorAttachments[0].loadAction = MTLLoadActionDontCare;
            rp.colorAttachments[0].storeAction = MTLStoreActionStore;
            id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rp];
            [enc setRenderPipelineState:psoSolid];
            [enc setFragmentBytes:&fgSeed length:sizeof(fgSeed) atIndex:0];
            [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
            [enc endEncoding];
            double b=nowMs(); [cb commit]; double c=nowMs();
            [cb waitUntilCompleted]; double f=nowMs();
            samples.push_back({f0,b,c,cb.GPUStartTime*1000.,cb.GPUEndTime*1000.,f});
            if (cb.error) errors.fetch_add(1, std::memory_order_relaxed);
            fgLat.push_back(f - f0);
            fgSeed++;
            totalSubmits.fetch_add(1, std::memory_order_relaxed);
        }
    }

    stop.store(true, std::memory_order_relaxed);
    dispatch_group_wait(grp, DISPATCH_TIME_FOREVER);

    for (auto z:samples) printf("F,%d,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f\n",count,z.a,z.b,z.c,z.d,z.e,z.f);
    std::sort(fgLat.begin(), fgLat.end());
    double sum = 0; uint64_t over16 = 0;
    for (double v : fgLat) { sum += v; if (v > 16.67) over16++; }
    double avg = fgLat.empty() ? 0 : sum / fgLat.size();
    double p50 = fgLat.empty() ? 0 : fgLat[fgLat.size() / 2];
    double p95 = fgLat.empty() ? 0 : fgLat[(size_t)(fgLat.size() * 0.95)];
    double p99 = fgLat.empty() ? 0 : fgLat[(size_t)(fgLat.size() * 0.99)];
    double mx  = fgLat.empty() ? 0 : fgLat.back();
    printf("PART2_RCS fg_frames=%zu total_submits=%llu avg_ms=%.3f p50_ms=%.3f p95_ms=%.3f p99_ms=%.3f max_ms=%.3f over16ms=%llu errors=%llu\n",
           fgLat.size(), (unsigned long long)totalSubmits.load(), avg, p50, p95, p99, mx,
           (unsigned long long)over16, (unsigned long long)errors.load());
    return errors.load() == 0 ? 0 : 1;
}

// Part 3: Heavy Compute + 4x MSAA + Depth/Stencil + Rapid Resource Allocation/Deallocation Churn

int main(int argc,char** argv) {
    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) return 2;
        NSError *err = nil;
        id<MTLLibrary> lib = [dev newLibraryWithSource:kShaderSrc options:nil error:&err];
        if (!lib) return 3;
        if(argc>1){ if(runWorkerMode(dev,lib,12.0))return 6; } else if (runPart2(8,dev,lib,12.0))return 5;
        extra_stats(); fflush(stdout);
        return 0;
    }
}
