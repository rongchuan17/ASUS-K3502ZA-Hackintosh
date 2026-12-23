// gpu_shortburst_bench.mm — Simulates Geekbench 7 Metal subtests: 5 cold bursts (separated by 1.3s idle) + 4 sustained windows
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/sysctl.h>
#include <time.h>
#include <unistd.h>

typedef struct {
    uint32_t ver, ncpu, tjmax, pkg;
    uint8_t  core[32], type[32];
    uint32_t eunit, pad;
    uint64_t epkg, eia, egt;
} XpSensors;

static int read_sensors(XpSensors *s) {
    size_t len = sizeof(*s); memset(s, 0, sizeof(*s));
    return sysctlbyname("debug.xepm.sensors", s, &len, NULL, 0);
}
static uint32_t rd_u32(const char *k) { uint32_t v = 0; size_t l = sizeof(v); sysctlbyname(k, &v, &l, NULL, 0); return v; }
static double now_s(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec * 1e-9; }

static const char *kMSL =
    "#include <metal_stdlib>\n"
    "using namespace metal;\n"
    "kernel void k_fma(device const float *in [[buffer(0)]],\n"
    "                  device float *out [[buffer(1)]],\n"
    "                  constant float &k [[buffer(2)]],\n"
    "                  uint gid [[thread_position_in_grid]]) {\n"
    "  float a = in[gid], b = a * 0.99991f + k, c = a * 1.00007f - k, d = a + b;\n"
    "  for (uint i = 0; i < 4096; ++i) {\n"
    "    a = fma(a, k, b); b = fma(b, k, c); c = fma(c, k, d); d = fma(d, k, a);\n"
    "  }\n"
    "  out[gid] = a + b + c + d;\n"
    "}\n";

int main(void) {
    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) { printf("NO METAL DEVICE\n"); return 1; }
        NSError *err = nil;
        id<MTLLibrary> lib = [dev newLibraryWithSource:@(kMSL) options:nil error:&err];
        id<MTLComputePipelineState> pso = [dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"k_fma"] error:&err];
        id<MTLCommandQueue> q = [dev newCommandQueue];
        const uint32_t N = 262144;
        id<MTLBuffer> bin = [dev newBufferWithLength:N * sizeof(float) options:MTLResourceStorageModeShared];
        id<MTLBuffer> bout = [dev newBufferWithLength:N * sizeof(float) options:MTLResourceStorageModeShared];
        float *p = (float *)bin.contents; for (uint32_t i = 0; i < N; ++i) p[i] = 1.0f + (float)(i & 255) * 0.001f;
        float k = 0.999991f;
        double flops_disp = (double)N * 4096.0 * 8.0;

        auto run_burst = [&](int ndisp) -> double {
            id<MTLCommandBuffer> cb = [q commandBuffer];
            id<MTLComputeCommandEncoder> enc = [cb computeCommandEncoder];
            [enc setComputePipelineState:pso];
            [enc setBuffer:bin offset:0 atIndex:0];
            [enc setBuffer:bout offset:0 atIndex:1];
            [enc setBytes:&k length:sizeof(k) atIndex:2];
            for (int i = 0; i < ndisp; ++i)
                [enc dispatchThreads:MTLSizeMake(N, 1, 1) threadsPerThreadgroup:MTLSizeMake(256, 1, 1)];
            [enc endEncoding];
            double t0 = now_s();
            [cb commit];
            [cb waitUntilCompleted];
            return now_s() - t0;
        };

        // Warmup pipeline
        run_burst(2);

        printf("[gt_min_mhz=%u] Cold-burst test (4x 15-disp bursts, 1.3s idle gap between each):\n", rd_u32("debug.xepm.gt_min_mhz"));
        double sum_cold = 0;
        for (int b = 0; b < 4; ++b) {
            usleep(1300000);
            uint32_t fpre = rd_u32("debug.xepm.gt_cur_floor_mhz");
            XpSensors s0, s1; read_sensors(&s0);
            double dt = run_burst(15); // ~128.8 GFLOPs (~125ms at 1500MHz, ~340ms at 450MHz!)
            read_sensors(&s1);
            uint32_t fpost = rd_u32("debug.xepm.gt_cur_floor_mhz");
            double gf = (flops_disp * 15.0) / (dt * 1e9);
            sum_cold += gf;
            printf("  burst %d: %5.0fms | %6.1f GFLOPS | floor %4u->%4uMHz | Temp=%2uC\n",
                   b, dt * 1e3, gf, fpre, fpost, s1.pkg);
        }
        printf("  COLD_AVG: %.1f GFLOPS\n", sum_cold / 4.0);

        // Sustained 4x 40-disp back-to-back
        double sum_sus = 0;
        for (int w = 0; w < 4; ++w) {
            double dt = run_burst(40);
            double gf = (flops_disp * 40.0) / (dt * 1e9);
            sum_sus += gf;
            printf("  sust %d:  %5.0fms | %6.1f GFLOPS | floor=%4uMHz busy=%3u%%\n",
                   w, dt * 1e3, gf, rd_u32("debug.xepm.gt_cur_floor_mhz"), rd_u32("debug.xepm.gt_busy_pct"));
        }
        printf("  SUST_AVG: %.1f GFLOPS\n", sum_sus / 4.0);
    }
    return 0;
}
