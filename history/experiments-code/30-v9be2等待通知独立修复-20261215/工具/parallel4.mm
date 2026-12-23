/*
 * Strict Generalization Multi-Queue RCS Workload v3 (P1-03 / Report 18)
 *
 * Hardened acceptance gates:
 *   - Verifies kern.bootsessionuuid before & after execution (non-empty, identical).
 *   - Requires ALL 4 IntelAccelerator health counters (xe-rec-resets, xe-rec-801-seen,
 *     xe-gpu-reset-diag-count, xe-wake-timeout-count) readable (>= 0) BEFORE and AFTER;
 *     missing/negative counters mark counters_valid=0, kernel_clean=0 and exit 3.
 *   - Requires all 4 deltas == 0 (negative or positive deltas fail with exit 2).
 *   - Requires fg_frames > 0 and cb_checked == 4 * bursts_per_queue * burst_depth + fg_frames (exit 4).
 *   - Supports --selftest-counters to verify counter classification offline without Metal.
 */

#import <Foundation/Foundation.h>
#import <IOKit/IOKitLib.h>
#import <Metal/Metal.h>
#include <dlfcn.h>
#include <dispatch/dispatch.h>
#include <mach/mach_time.h>
#include <sys/sysctl.h>
#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

static double nowMs() {
    static mach_timebase_info_data_t tb = {0, 0};
    if (tb.denom == 0) mach_timebase_info(&tb);
    return (double)mach_absolute_time() * tb.numer / tb.denom / 1e6;
}

struct KernelHealthSnap {
    int64_t resets = -1;
    int64_t rec801 = -1;
    int64_t diagCount = -1;
    int64_t wakeTimeouts = -1;
};

struct KernelHealthEval {
    bool bootValid = false;
    bool bootMatched = false;
    bool countersValid = false;
    bool deltaNonNegative = false;
    bool zeroDeltas = false;
    bool kernelClean = false;
    int64_t resetDelta = -1;
    int64_t r801Delta = -1;
    int64_t diagDelta = -1;
    int64_t wakeToDelta = -1;
};

static KernelHealthEval evaluateKernelHealth(
    const KernelHealthSnap &before,
    const KernelHealthSnap &after,
    const std::string &bootBefore,
    const std::string &bootAfter) {
    KernelHealthEval ev{};
    ev.bootValid = !bootBefore.empty() && !bootAfter.empty();
    ev.bootMatched = ev.bootValid && (bootBefore == bootAfter);

    const bool bOk = (before.resets >= 0 && before.rec801 >= 0 && before.diagCount >= 0 && before.wakeTimeouts >= 0);
    const bool aOk = (after.resets >= 0 && after.rec801 >= 0 && after.diagCount >= 0 && after.wakeTimeouts >= 0);
    ev.countersValid = bOk && aOk;
    if (ev.countersValid) {
        ev.resetDelta = after.resets - before.resets;
        ev.r801Delta = after.rec801 - before.rec801;
        ev.diagDelta = after.diagCount - before.diagCount;
        ev.wakeToDelta = after.wakeTimeouts - before.wakeTimeouts;
        ev.deltaNonNegative = (ev.resetDelta >= 0 && ev.r801Delta >= 0 && ev.diagDelta >= 0 && ev.wakeToDelta >= 0);
        ev.zeroDeltas = (ev.resetDelta == 0 && ev.r801Delta == 0 && ev.diagDelta == 0 && ev.wakeToDelta == 0);
    }
    ev.kernelClean = ev.bootMatched && ev.countersValid && ev.zeroDeltas;
    return ev;
}

static std::string readBootSessionUUID() {
    char buf[128] = {0};
    size_t sz = sizeof(buf) - 1;
    if (sysctlbyname("kern.bootsessionuuid", buf, &sz, nullptr, 0) != 0) return "";
    buf[sizeof(buf) - 1] = '\0';
    return std::string(buf);
}

static int64_t readPropInt(io_registry_entry_t entry, CFStringRef key) {
    CFTypeRef val = IORegistryEntryCreateCFProperty(entry, key, kCFAllocatorDefault, 0);
    if (!val) return -1;
    int64_t out = -1;
    if (CFGetTypeID(val) == CFNumberGetTypeID()) {
        CFNumberGetValue((CFNumberRef)val, kCFNumberSInt64Type, &out);
    }
    CFRelease(val);
    return out;
}

static KernelHealthSnap sampleKernelHealth() {
    KernelHealthSnap s{};
    CFMutableDictionaryRef match = IOServiceMatching("IntelAccelerator");
    if (!match) return s;
    io_iterator_t it = IO_OBJECT_NULL;
    if (IOServiceGetMatchingServices(kIOMasterPortDefault, match, &it) == KERN_SUCCESS) {
        io_object_t svc = IOIteratorNext(it);
        if (svc) {
            s.resets = readPropInt(svc, CFSTR("xe-rec-resets"));
            s.rec801 = readPropInt(svc, CFSTR("xe-rec-801-seen"));
            s.diagCount = readPropInt(svc, CFSTR("xe-gpu-reset-diag-count"));
            s.wakeTimeouts = readPropInt(svc, CFSTR("xe-wake-timeout-count"));
            IOObjectRelease(svc);
        }
        IOObjectRelease(it);
    }
    return s;
}

static int runCounterSelftest() {
    struct Case {
        const char *name;
        KernelHealthSnap b;
        KernelHealthSnap a;
        const char *bb;
        const char *ba;
        int wantClean;
    } cases[] = {
        {"absent_all", {-1,-1,-1,-1}, {-1,-1,-1,-1}, "B1", "B1", 0},
        {"true_zero", {0,0,0,0}, {0,0,0,0}, "B1", "B1", 1},
        {"rec801_absent_end", {0,0,0,0}, {0,-1,0,0}, "B1", "B1", 0},
        {"reset_increased", {0,0,0,0}, {1,0,0,0}, "B1", "B1", 0},
        {"negative_delta", {2,0,0,0}, {1,0,0,0}, "B1", "B1", 0},
        {"boot_session_changed", {0,0,0,0}, {0,0,0,0}, "B1", "B2", 0},
    };
    int fail = 0;
    for (const auto &c : cases) {
        KernelHealthEval e = evaluateKernelHealth(c.b, c.a, c.bb, c.ba);
        int got = e.kernelClean ? 1 : 0;
        printf("SELFTEST %s countersValid=%d bootMatched=%d kernelClean=%d want=%d\n",
               c.name, e.countersValid ? 1 : 0, e.bootMatched ? 1 : 0, got, c.wantClean);
        if (got != c.wantClean) fail++;
    }
    return fail ? 1 : 0;
}

static NSString *const kSrc = @R"(
#include <metal_stdlib>
using namespace metal;
struct VOut { float4 pos [[position]]; float2 uv; };
vertex VOut vs_q(uint vid [[vertex_id]]) {
    const float2 p[3] = { float2(-1,-1), float2(3,-1), float2(-1,3) };
    VOut o; o.pos = float4(p[vid], 0.5, 1.0); o.uv = p[vid] * 0.5 + 0.5; return o;
}
fragment float4 fs_bg(VOut in [[stage_in]], constant uint &seed [[buffer(0)]]) {
    float2 z = in.uv * 2.0 - 1.0; float acc = 0.0;
    for (int i = 0; i < 40; ++i) {
        z = float2(z.x*z.x - z.y*z.y + 0.285, 2.0*z.x*z.y + 0.01);
        acc += sin(dot(z, z) + float(seed + i) * 0.01);
    }
    return float4(fract(acc), 0.3, 0.5, 1.0);
}
fragment float4 fs_fg(VOut in [[stage_in]], constant uint &seed [[buffer(0)]]) {
    return float4(float(seed & 255u)/255.0, 0.4, 0.8, 1.0);
}
)";

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc >= 2 && (strcmp(argv[1], "--help") == 0 || strcmp(argv[1], "-h") == 0)) {
            printf("Usage: %s [bursts_per_queue=180] [burst_depth=4] [--selftest-counters]\n", argv[0]);
            return 0;
        }
        if (argc >= 2 && strcmp(argv[1], "--selftest-counters") == 0) {
            return runCounterSelftest();
        }
        const int burstsPerQueue = (argc >= 2) ? atoi(argv[1]) : 180;
        const int burstDepth = (argc >= 3) ? atoi(argv[2]) : 4;
        if (burstsPerQueue <= 0 || burstDepth <= 0) return 2;

        std::string bootBefore = readBootSessionUUID();
        KernelHealthSnap healthBefore = sampleKernelHealth();
        if (bootBefore.empty() || healthBefore.resets < 0 || healthBefore.rec801 < 0 ||
            healthBefore.diagCount < 0 || healthBefore.wakeTimeouts < 0) {
            fprintf(stderr, "ABORT_BEFORE_LOAD: unreadable boot_session or IntelAccelerator health counters (r=%lld, r801=%lld, d=%lld, w=%lld)\n",
                    (long long)healthBefore.resets, (long long)healthBefore.rec801,
                    (long long)healthBefore.diagCount, (long long)healthBefore.wakeTimeouts);
            return 3;
        }

        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) return 2;
        NSError *err = nil;
        id<MTLLibrary> lib = [dev newLibraryWithSource:kSrc options:nil error:&err];
        if (!lib) return 3;

        auto makePso = [&](NSString *fn) {
            MTLRenderPipelineDescriptor *d = [MTLRenderPipelineDescriptor new];
            d.vertexFunction = [lib newFunctionWithName:@"vs_q"];
            d.fragmentFunction = [lib newFunctionWithName:fn];
            d.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
            return [dev newRenderPipelineStateWithDescriptor:d error:nil];
        };
        id<MTLRenderPipelineState> psoBg = makePso(@"fs_bg");
        id<MTLRenderPipelineState> psoFg = makePso(@"fs_fg");

        constexpr int kBG = 4;
        id<MTLCommandQueue> qfg = [dev newCommandQueue];
        id<MTLCommandQueue> qbg[kBG];
        id<MTLTexture> tfg;
        id<MTLTexture> tbg[kBG];
        MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:512 height:512 mipmapped:NO];
        td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
        td.storageMode = MTLStorageModePrivate;
        tfg = [dev newTextureWithDescriptor:td];
        for (int i = 0; i < kBG; i++) { qbg[i] = [dev newCommandQueue]; tbg[i] = [dev newTextureWithDescriptor:td]; }

        std::atomic<int> bgDone{0};
        std::atomic<uint64_t> errors{0};
        std::atomic<uint64_t> cbChecked{0};
        auto *bgDonePtr = &bgDone;
        auto *errPtr = &errors;
        auto *cbCheckedPtr = &cbChecked;
        dispatch_group_t grp = dispatch_group_create();
        struct Sample {double start, returned, completed, gpuBegin, gpuFinish;};
        std::vector<Sample> samples((size_t)kBG * burstsPerQueue * burstDepth);
        Sample *data=samples.data();
        double t0 = nowMs();

        for (int i = 0; i < kBG; i++) {
            id<MTLCommandQueue> qi = qbg[i];
            id<MTLTexture> ti = tbg[i];
            dispatch_group_async(grp, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
                uint32_t s = (uint32_t)(i * 101 + 1);
                std::vector<id<MTLCommandBuffer>> burstCBs;
                burstCBs.reserve((size_t)burstDepth);
                for (int r = 0; r < burstsPerQueue; r++) {
                    @autoreleasepool {
                        burstCBs.clear();
                        id<MTLCommandBuffer> last = nil;
                        for (int b = 0; b < burstDepth; b++) {
                            id<MTLCommandBuffer> cb = [qi commandBuffer];
                            MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                            rp.colorAttachments[0].texture = ti;
                            rp.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                            rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                            id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
                            [re setRenderPipelineState:psoBg];
                            [re setFragmentBytes:&s length:4 atIndex:0];
                            [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                            [re endEncoding];
                            Sample *rec=data+((size_t)i*burstsPerQueue+r)*burstDepth+b;
                            [cb addCompletedHandler:^(id<MTLCommandBuffer> done){rec->completed=nowMs();}];
                            rec->start=nowMs();
                            [cb commit];
                            rec->returned=nowMs();
                            burstCBs.push_back(cb);
                            last = cb; s++;
                        }
                        [last waitUntilCompleted];
                        int readbackIndex=0;
                        for (id<MTLCommandBuffer> cb : burstCBs) {
                            Sample *entry=data+((size_t)i*burstsPerQueue+r)*burstDepth+readbackIndex++;
                            entry->gpuBegin=1000.0*cb.GPUStartTime;
                            entry->gpuFinish=1000.0*cb.GPUEndTime;
                            cbCheckedPtr->fetch_add(1, std::memory_order_relaxed);
                            if (cb.status != MTLCommandBufferStatusCompleted || cb.error != nil) {
                                errPtr->fetch_add(1, std::memory_order_relaxed);
                            }
                        }
                    }
                }
                bgDonePtr->fetch_add(1, std::memory_order_release);
            });
        }

        std::vector<double> fgLat;
        fgLat.reserve(10000);
        uint32_t fgSeed = 1;
        while (bgDone.load(std::memory_order_acquire) < kBG) {
            @autoreleasepool {
                double f0 = nowMs();
                id<MTLCommandBuffer> cb = [qfg commandBuffer];
                MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                rp.colorAttachments[0].texture = tfg;
                rp.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
                [re setRenderPipelineState:psoFg];
                [re setFragmentBytes:&fgSeed length:4 atIndex:0];
                [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                [re endEncoding];
                [cb commit];
                [cb waitUntilCompleted];
                cbChecked.fetch_add(1, std::memory_order_relaxed);
                if (cb.status != MTLCommandBufferStatusCompleted || cb.error != nil) {
                    errors.fetch_add(1, std::memory_order_relaxed);
                }
                fgLat.push_back(nowMs() - f0);
                fgSeed++;
            }
        }
        dispatch_group_wait(grp, DISPATCH_TIME_FOREVER);
        double elapsed = nowMs() - t0;
        std::string bootAfter = readBootSessionUUID();
        KernelHealthSnap healthAfter = sampleKernelHealth();
        KernelHealthEval ev = evaluateKernelHealth(healthBefore, healthAfter, bootBefore, bootAfter);

        std::sort(fgLat.begin(), fgLat.end());
        double p50 = fgLat.empty() ? 0 : fgLat[fgLat.size() / 2];
        double p95 = fgLat.empty() ? 0 : fgLat[(size_t)(fgLat.size() * 0.95)];
        double p99 = fgLat.empty() ? 0 : fgLat[(size_t)(fgLat.size() * 0.99)];
        double mx = fgLat.empty() ? 0 : fgLat.back();

        const uint64_t expectedCb = (uint64_t)kBG * (uint64_t)burstsPerQueue * (uint64_t)burstDepth + (uint64_t)fgLat.size();
        const bool cbExact = (fgLat.size() > 0) && (cbChecked.load() == expectedCb);

        printf("P104_GEN_V3 boot=%s boot_matched=%d counters_valid=%d bg_queues=%d depth=%d bg_draws=%d elapsed_ms=%.2f fg_frames=%zu cb_checked=%llu cb_expected=%llu cb_exact=%d p50_ms=%.3f p95_ms=%.3f p99_ms=%.3f max_ms=%.3f reset_delta=%lld rec801_delta=%lld diag_delta=%lld wake_to_delta=%lld kernel_clean=%d errors=%llu\n",
               bootAfter.c_str(), ev.bootMatched ? 1 : 0, ev.countersValid ? 1 : 0,
               kBG, burstDepth, kBG * burstsPerQueue * burstDepth, elapsed, fgLat.size(),
               (unsigned long long)cbChecked.load(), (unsigned long long)expectedCb, cbExact ? 1 : 0,
               p50, p95, p99, mx,
               (long long)ev.resetDelta, (long long)ev.r801Delta, (long long)ev.diagDelta, (long long)ev.wakeToDelta,
               ev.kernelClean ? 1 : 0, (unsigned long long)errors.load());

        const char *path=getenv("V9MTL_STATS_PATH");
        void *drv=dlopen(path?path:"/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",RTLD_NOLOAD|RTLD_LAZY);
        if (!drv) return 21;
        using U=uint64_t;
        auto pace=(void(*)(U*,U*,U*,U*,U*))dlsym(drv,"v9mtlinitfix_get_v49_stats");
        auto split=(void(*)(U*,U*,U*))dlsym(drv,"v9mtlinitfix_get_stats");
        auto dep=(void(*)(U*,U*))dlsym(drv,"v9mtlinitfix_get_dependency_stats");
        auto tracker=(void(*)(U*,U*,U*,U*))dlsym(drv,"v9mtlinitfix_get_tracking_stats");
        if (!pace || !split || !dep || !tracker) return 22;
        U waits=0,timeouts=0,sw=0,skips=0,handoffs=0,oom=0,sto=0;
        pace(nullptr,nullptr,nullptr,&waits,&timeouts);
        split(nullptr,&sw,nullptr);dep(&skips,&handoffs);tracker(nullptr,nullptr,&oom,&sto);
        printf("DRIVER waits=%llu timeouts=%llu split=%llu skips=%llu handoffs=%llu oom=%llu split_tmo=%llu\n",waits,timeouts,sw,skips,handoffs,oom,sto);
        if (argc!=4) return 23;
        FILE *out=fopen(argv[3],"wx");if(!out)return 24;
        fprintf(out,"queue,idx,start,returned,completed,gpuBegin,gpuFinish\n");
        int k=0;
        for (auto &m:samples) {
            fprintf(out,"%d,%d,%.6f,%.6f,%.6f,%.6f,%.6f\n",k/(burstsPerQueue*burstDepth),k,m.start,m.returned,m.completed,m.gpuBegin,m.gpuFinish);
            ++k;
        }
        if(fclose(out))return 25;
        if (errors.load() != 0) return 1;
        if (!ev.countersValid || !ev.bootMatched) return 3;
        if (!ev.kernelClean) return 2;
        if (!cbExact) return 4;
        return 0;
    }
}
