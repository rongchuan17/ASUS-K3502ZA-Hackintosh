#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <dlfcn.h>
#import <mach/mach.h>
#import <mach/mach_time.h>
#import <pthread.h>
#import <stdint.h>
#import <stdio.h>
#import <stdlib.h>
#import <string.h>
#import <time.h>
#import <unistd.h>

static inline uint64_t now_ns(void) {
    return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
}

static inline uint64_t thread_cpu_ns(void) {
    return clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID);
}

static int cmp_u64(const void *a, const void *b) {
    uint64_t x = *(const uint64_t *)a;
    uint64_t y = *(const uint64_t *)b;
    return (x > y) - (x < y);
}

static uint64_t pct_u64(uint64_t *sorted, size_t n, double p) {
    if (n == 0) return 0;
    size_t idx = (size_t)((double)(n - 1) * p);
    if (idx >= n) idx = n - 1;
    return sorted[idx];
}

static const char *kComputeSrc =
    "#include <metal_stdlib>\n"
    "using namespace metal;\n"
    "kernel void touch_buf(device uint *out [[buffer(0)]], uint id [[thread_position_in_grid]]) {\n"
    "    if (id == 0) out[0] = out[0] + 1u;\n"
    "}\n";

static const char *kShaderSrc =
    "#include <metal_stdlib>\n"
    "using namespace metal;\n"
    "struct VOut { float4 pos [[position]]; };\n"
    "vertex VOut v_tri(uint vid [[vertex_id]]) {\n"
    "    VOut o;\n"
    "    float2 pts[3] = { float2(-0.5, -0.5), float2(0.5, -0.5), float2(0.0, 0.5) };\n"
    "    o.pos = float4(pts[vid % 3], 0.0, 1.0);\n"
    "    return o;\n"
    "}\n"
    "fragment float4 f_tri() { return float4(0.25, 0.5, 0.75, 1.0); }\n";

static int bench_commit_overhead(id<MTLDevice> dev, int warmup, int iters) {
    id<MTLCommandQueue> q = [dev newCommandQueue];
    if (!q) return 2;
    NSError *err = nil;
    id<MTLLibrary> lib = [dev newLibraryWithSource:[NSString stringWithUTF8String:kComputeSrc] options:nil error:&err];
    if (!lib) return 3;
    id<MTLFunction> fn = [lib newFunctionWithName:@"touch_buf"];
    id<MTLComputePipelineState> pso = [dev newComputePipelineStateWithFunction:fn error:&err];
    [fn release];
    [lib release];
    if (!pso) { [q release]; return 4; }
    id<MTLBuffer> buf = [dev newBufferWithLength:256 options:MTLResourceStorageModeShared];

    for (int i = 0; i < warmup; i++) {
        @autoreleasepool {
            id<MTLCommandBuffer> cb = [q commandBuffer];
            id<MTLComputeCommandEncoder> ce = [cb computeCommandEncoder];
            [ce setComputePipelineState:pso];
            [ce setBuffer:buf offset:0 atIndex:0];
            [ce dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
            [ce endEncoding];
            [cb commit];
            if ((i & 31) == 31) [cb waitUntilCompleted];
        }
    }
    id<MTLCommandBuffer> syncCb = [q commandBuffer];
    [syncCb commit];
    [syncCb waitUntilCompleted];

    uint64_t *commit_ns = (uint64_t *)calloc((size_t)iters, sizeof(uint64_t));
    uint64_t total_cpu = 0;
    uint64_t t_start = now_ns();
    for (int i = 0; i < iters; i++) {
        @autoreleasepool {
            id<MTLCommandBuffer> cb = [q commandBuffer];
            id<MTLComputeCommandEncoder> ce = [cb computeCommandEncoder];
            [ce setComputePipelineState:pso];
            [ce setBuffer:buf offset:0 atIndex:0];
            [ce dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
            [ce endEncoding];
            uint64_t c0 = thread_cpu_ns();
            uint64_t w0 = now_ns();
            [cb commit];
            uint64_t w1 = now_ns();
            uint64_t c1 = thread_cpu_ns();
            commit_ns[i] = w1 - w0;
            total_cpu += (c1 - c0);
            if ((i & 31) == 31 || i == iters - 1) [cb waitUntilCompleted];
        }
    }
    uint64_t t_end = now_ns();
    qsort(commit_ns, (size_t)iters, sizeof(uint64_t), cmp_u64);
    uint64_t p50 = pct_u64(commit_ns, (size_t)iters, 0.50);
    uint64_t p99 = pct_u64(commit_ns, (size_t)iters, 0.99);
    double mean_commit_ns = 0.0;
    for (int i = 0; i < iters; i++) mean_commit_ns += (double)commit_ns[i];
    mean_commit_ns /= (double)iters;

    printf("RESULT mode=commit_overhead iters=%d total_wall_ms=%.3f commit_cpu_ns=%.1f commit_wall_mean_ns=%.1f p50_ns=%llu p99_ns=%llu\n",
           iters, (double)(t_end - t_start) / 1e6, (double)total_cpu / (double)iters, mean_commit_ns,
           (unsigned long long)p50, (unsigned long long)p99);

    free(commit_ns);
    [buf release];
    [pso release];
    [q release];
    return 0;
}

typedef struct {
    id<MTLDevice> dev;
    id<MTLCommandQueue> q1;
    id<MTLCommandQueue> q2;
    id<MTLComputePipelineState> cpso;
    id<MTLRenderPipelineState> rpso;
    int tid;
    int iters;
    uint64_t *lat_ns;
    int status;
} MqWorkerArg;

static void *mq_worker(void *p) {
    MqWorkerArg *a = (MqWorkerArg *)p;
    id<MTLBuffer> buf = [a->dev newBufferWithLength:256 options:MTLResourceStorageModeShared];
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                  width:64 height:64 mipmapped:NO];
    td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    td.storageMode = MTLStorageModePrivate;
    id<MTLTexture> tex = [a->dev newTextureWithDescriptor:td];

    for (int i = 0; i < a->iters; i++) {
        @autoreleasepool {
            id<MTLCommandQueue> q = (a->q2 && (i & 1)) ? a->q2 : a->q1;
            uint64_t t0 = now_ns();
            id<MTLCommandBuffer> cb = [q commandBuffer];
            if ((i + a->tid) & 1) {
                MTLRenderPassDescriptor *rpd = [MTLRenderPassDescriptor renderPassDescriptor];
                rpd.colorAttachments[0].texture = tex;
                rpd.colorAttachments[0].loadAction = MTLLoadActionClear;
                rpd.colorAttachments[0].storeAction = MTLStoreActionStore;
                rpd.colorAttachments[0].clearColor = MTLClearColorMake(0.1, 0.2, 0.3, 1.0);
                id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rpd];
                [re setRenderPipelineState:a->rpso];
                [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                [re endEncoding];
            } else {
                id<MTLComputeCommandEncoder> ce = [cb computeCommandEncoder];
                [ce setComputePipelineState:a->cpso];
                [ce setBuffer:buf offset:0 atIndex:0];
                [ce dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
                [ce endEncoding];
            }
            [cb commit];
            if ((i & 7) == 7 || i == a->iters - 1) [cb waitUntilCompleted];
            uint64_t t1 = now_ns();
            a->lat_ns[i] = t1 - t0;
        }
    }
    [tex release];
    [buf release];
    a->status = 0;
    return NULL;
}

static int bench_multiqueue(id<MTLDevice> dev, int nthreads, int nqueues, int iters_per_thread) {
    NSError *err = nil;
    id<MTLLibrary> clib = [dev newLibraryWithSource:[NSString stringWithUTF8String:kComputeSrc] options:nil error:&err];
    id<MTLLibrary> rlib = [dev newLibraryWithSource:[NSString stringWithUTF8String:kShaderSrc] options:nil error:&err];
    if (!clib || !rlib) return 5;
    id<MTLFunction> cfn = [clib newFunctionWithName:@"touch_buf"];
    id<MTLFunction> vfn = [rlib newFunctionWithName:@"v_tri"];
    id<MTLFunction> ffn = [rlib newFunctionWithName:@"f_tri"];
    id<MTLComputePipelineState> cpso = [dev newComputePipelineStateWithFunction:cfn error:&err];
    MTLRenderPipelineDescriptor *rpd = [MTLRenderPipelineDescriptor new];
    rpd.vertexFunction = vfn;
    rpd.fragmentFunction = ffn;
    rpd.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
    id<MTLRenderPipelineState> rpso = [dev newRenderPipelineStateWithDescriptor:rpd error:&err];
    [rpd release]; [cfn release]; [vfn release]; [ffn release]; [clib release]; [rlib release];
    if (!cpso || !rpso) return 6;

    id<MTLCommandQueue> queues[8] = {0};
    for (int i = 0; i < nqueues; i++) queues[i] = [dev newCommandQueue];

    MqWorkerArg args[8];
    pthread_t th[8];
    uint64_t *all_lat = (uint64_t *)calloc((size_t)(nthreads * iters_per_thread), sizeof(uint64_t));

    uint64_t t0 = now_ns();
    for (int t = 0; t < nthreads; t++) {
        args[t].dev = dev;
        args[t].q1 = queues[t % nqueues];
        args[t].q2 = (nqueues > nthreads) ? queues[(t + nthreads) % nqueues] : NULL;
        args[t].cpso = cpso;
        args[t].rpso = rpso;
        args[t].tid = t;
        args[t].iters = iters_per_thread;
        args[t].lat_ns = all_lat + (size_t)t * (size_t)iters_per_thread;
        args[t].status = -1;
        pthread_create(&th[t], NULL, mq_worker, &args[t]);
    }
    for (int t = 0; t < nthreads; t++) pthread_join(th[t], NULL);
    uint64_t t1 = now_ns();

    size_t total = (size_t)nthreads * (size_t)iters_per_thread;
    qsort(all_lat, total, sizeof(uint64_t), cmp_u64);
    uint64_t p50 = pct_u64(all_lat, total, 0.50);
    uint64_t p99 = pct_u64(all_lat, total, 0.99);
    double wall_ms = (double)(t1 - t0) / 1e6;
    double throughput = (double)total / ((double)(t1 - t0) / 1e9);

    printf("RESULT mode=multiqueue threads=%d queues=%d total_cbs=%zu wall_ms=%.3f cbs_per_s=%.1f p50_us=%.2f p99_us=%.2f\n",
           nthreads, nqueues, total, wall_ms, throughput, (double)p50 / 1e3, (double)p99 / 1e3);

    free(all_lat);
    for (int i = 0; i < nqueues; i++) [queues[i] release];
    [cpso release]; [rpso release];
    return 0;
}

static int bench_render_encoder(id<MTLDevice> dev, int warmup, int iters) {
    id<MTLCommandQueue> q = [dev newCommandQueue];
    if (!q) return 2;
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                  width:256 height:256 mipmapped:NO];
    td.usage = MTLTextureUsageRenderTarget;
    td.storageMode = MTLStorageModePrivate;
    id<MTLTexture> tex = [dev newTextureWithDescriptor:td];
    if (!tex) { [q release]; return 9; }

    id<MTLCommandBuffer> pending[32]={0};
    for (int i = 0; i < warmup; i++) {
        @autoreleasepool {
            id<MTLCommandBuffer> cb = [q commandBuffer];
            MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
            rp.colorAttachments[0].texture = tex;
            rp.colorAttachments[0].loadAction = MTLLoadActionClear;
            rp.colorAttachments[0].storeAction = MTLStoreActionStore;
            id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
            [re endEncoding];
            if(!re || !cb)return 10;
            pending[i&31]=[cb retain];
            [cb commit];
            if ((i & 31) == 31 || i == warmup - 1) {
                [cb waitUntilCompleted];
                for(int j=0;j<=(i&31);++j) {
                    if(pending[j].status!=MTLCommandBufferStatusCompleted || pending[j].error) return 11;
                    [pending[j] release];pending[j]=nil;
                }
            }
        }
    }
    id<MTLCommandBuffer> syncCb = [q commandBuffer];
    [syncCb commit];
    [syncCb waitUntilCompleted];
    if (!syncCb || syncCb.status!=MTLCommandBufferStatusCompleted || syncCb.error) return 12;

    uint64_t *enc_ns = (uint64_t *)calloc((size_t)iters, sizeof(uint64_t));
    uint64_t total_cpu = 0;
    for (int i = 0; i < iters; i++) {
        @autoreleasepool {
            id<MTLCommandBuffer> cb = [q commandBuffer];
            MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
            rp.colorAttachments[0].texture = tex;
            rp.colorAttachments[0].loadAction = MTLLoadActionClear;
            rp.colorAttachments[0].storeAction = MTLStoreActionStore;
            uint64_t c0 = thread_cpu_ns();
            uint64_t w0 = now_ns();
            id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
            uint64_t w1 = now_ns();
            uint64_t c1 = thread_cpu_ns();
            [re endEncoding];
            if(!re || !cb)return 10;
            pending[i&31]=[cb retain];
            [cb commit];
            enc_ns[i] = w1 - w0;
            total_cpu += (c1 - c0);
            if ((i & 31) == 31 || i == iters - 1) {
                [cb waitUntilCompleted];
                for(int j=0;j<=(i&31);++j) {
                    if(pending[j].status!=MTLCommandBufferStatusCompleted || pending[j].error) return 11;
                    [pending[j] release];pending[j]=nil;
                }
            }
        }
    }
    qsort(enc_ns, (size_t)iters, sizeof(uint64_t), cmp_u64);
    double mean_ns = 0.0;
    for (int i = 0; i < iters; i++) mean_ns += (double)enc_ns[i];
    mean_ns /= (double)iters;
    printf("RESULT mode=render_enc_overhead iters=%d enc_cpu_ns=%.1f enc_wall_mean_ns=%.1f p50_ns=%llu p99_ns=%llu\n",
           iters, (double)total_cpu / (double)iters, mean_ns,
           (unsigned long long)pct_u64(enc_ns, (size_t)iters, 0.50),
           (unsigned long long)pct_u64(enc_ns, (size_t)iters, 0.99));
    free(enc_ns);
    [tex release];
    [q release];
    return 0;
}

static int bench_pacing_120hz(id<MTLDevice> dev, int frames) {
    NSError *err = nil;
    id<MTLLibrary> rlib = [dev newLibraryWithSource:[NSString stringWithUTF8String:kShaderSrc] options:nil error:&err];
    if (!rlib) return 7;
    id<MTLFunction> vfn = [rlib newFunctionWithName:@"v_tri"];
    id<MTLFunction> ffn = [rlib newFunctionWithName:@"f_tri"];
    MTLRenderPipelineDescriptor *rpd = [MTLRenderPipelineDescriptor new];
    rpd.vertexFunction = vfn;
    rpd.fragmentFunction = ffn;
    rpd.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
    id<MTLRenderPipelineState> rpso = [dev newRenderPipelineStateWithDescriptor:rpd error:&err];
    [rpd release]; [vfn release]; [ffn release]; [rlib release];
    if (!rpso) return 8;

    id<MTLCommandQueue> q = [dev newCommandQueue];
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                  width:256 height:256 mipmapped:NO];
    td.usage = MTLTextureUsageRenderTarget;
    td.storageMode = MTLStorageModePrivate;
    id<MTLTexture> tex = [dev newTextureWithDescriptor:td];

    mach_timebase_info_data_t tb;
    mach_timebase_info(&tb);
    const uint64_t target_ns = 8333333ull; // 120 Hz
    const uint64_t target_ticks = (target_ns * tb.denom) / tb.numer;
    uint64_t *work_ns = (uint64_t *)calloc((size_t)frames, sizeof(uint64_t));
    uint64_t *interval_ns = (uint64_t *)calloc((size_t)frames, sizeof(uint64_t));
    int hits = 0;

    uint64_t next_tick = mach_absolute_time();
    uint64_t prev_done = now_ns();
    for (int i = 0; i < frames; i++) {
        @autoreleasepool {
            uint64_t f0 = now_ns();
            id<MTLCommandBuffer> cb = [q commandBuffer];
            MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
            rp.colorAttachments[0].texture = tex;
            rp.colorAttachments[0].loadAction = MTLLoadActionClear;
            rp.colorAttachments[0].storeAction = MTLStoreActionStore;
            id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
            [re setRenderPipelineState:rpso];
            [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
            [re endEncoding];
            [cb commit];
            [cb waitUntilCompleted];
            uint64_t f1 = now_ns();
            if (!cb || !re || !tex || cb.error || cb.status != MTLCommandBufferStatusCompleted) return 12;
            work_ns[i] = f1 - f0;

            next_tick += target_ticks;
            if (mach_absolute_time() < next_tick) {
                mach_wait_until(next_tick);
            } else {
                next_tick = mach_absolute_time();
            }
            uint64_t done = now_ns();
            uint64_t dt = done - prev_done;
            prev_done = done;
            interval_ns[i] = dt;
            if (work_ns[i] <= target_ns && dt <= target_ns + 2200000ull) hits++;
        }
    }
    qsort(work_ns, (size_t)frames, sizeof(uint64_t), cmp_u64);
    qsort(interval_ns, (size_t)frames, sizeof(uint64_t), cmp_u64);
    printf("RESULT mode=pacing_120hz frames=%d hits=%d hit_pct=%.2f gpu_p50_us=%.1f gpu_p99_us=%.1f interval_p50_ms=%.3f interval_p99_ms=%.3f\n",
           frames, hits, 100.0 * hits / frames,
           (double)pct_u64(work_ns, (size_t)frames, 0.50) / 1e3,
           (double)pct_u64(work_ns, (size_t)frames, 0.99) / 1e3,
           (double)pct_u64(interval_ns, (size_t)frames, 0.50) / 1e6,
           (double)pct_u64(interval_ns, (size_t)frames, 0.99) / 1e6);

    free(work_ns);
    free(interval_ns);
    [tex release];
    [q release];
    [rpso release];
    return 0;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        void (*ensureFn)(void) = (void (*)(void))dlsym(RTLD_DEFAULT, "v9mtlinitfix_ensure_installed");
        if (ensureFn) ensureFn();

        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) {
            fprintf(stderr, "ERROR: MTLCreateSystemDefaultDevice returned nil\n");
            return 1;
        }
        const char *mode = (argc > 1) ? argv[1] : "all";
        if (strcmp(mode, "commit") == 0) return bench_commit_overhead(dev, 300, 2000);
        if (strcmp(mode, "mq2x2") == 0) return bench_multiqueue(dev, 2, 2, 128);
        if (strcmp(mode, "mq4x2") == 0) return bench_multiqueue(dev, 2, 4, 128);
        if (strcmp(mode, "mq4x4") == 0) return bench_multiqueue(dev, 4, 4, 128);
        if (strcmp(mode, "pace120") == 0) return bench_pacing_120hz(dev, 120);
        if (strcmp(mode, "render_enc") == 0) return bench_render_encoder(dev, 300, 2000);
        if (strcmp(mode, "all") == 0) {
            int rc = 0;
            rc |= bench_commit_overhead(dev, 300, 2000);
            rc |= bench_render_encoder(dev, 300, 2000);
            rc |= bench_multiqueue(dev, 2, 2, 128);
            rc |= bench_multiqueue(dev, 2, 4, 128);
            rc |= bench_multiqueue(dev, 4, 4, 128);
            rc |= bench_pacing_120hz(dev, 120);
            return rc;
        }
        return 10;
    }
}
