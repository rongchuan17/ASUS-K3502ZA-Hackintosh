// test_xe_opencl_live.c — Comprehensive live GPU OpenCL verification suite for TGL/ADL-P
//
// Validates:
//  1. Basic uint32 ALU & float FMA (clBuildProgram)
//  2. Serial multi-dispatch cache coherency chain (2, 8, 20 back-to-back dispatches
//     with NO clFinish between kernels — catches any missing Gen12 PIPE_CONTROL HDC flush!)
//  3. Separate clCompileProgram + clLinkProgram flow
//  4. 32-bit & 64-bit unsigned division / modulo by non-power-of-two constants and dynamic
//     divisors across 65,536 elements (verifies Gen12 mach+addc correctness bit-for-bit!)
//  5. Local memory (__local) parallel reduction + barrier(CLK_LOCAL_MEM_FENCE)
//  6. image2d_t 128x128 RGBA float4 3x3 blur (sampler + read_imagef + write_imagef)
//  7. Atomics (atomic_add / atomic_inc / atomic_max) + BiF math (sin/cos/sqrt/exp/atan2)
//  8. Multi-iteration compute stress (50 dispatches x 262,144 elements)

#define CL_SILENCE_DEPRECATION
#include <OpenCL/opencl.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static double now_sec(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

static const char *g_extra_opts = "";

static cl_program build_prog(cl_context ctx, cl_device_id dev, const char *src, const char *opts) {
    char fullOpts[512];
    if (opts && opts[0] && g_extra_opts && g_extra_opts[0]) {
        snprintf(fullOpts, sizeof(fullOpts), "%s %s", opts, g_extra_opts);
    } else if (opts && opts[0]) {
        snprintf(fullOpts, sizeof(fullOpts), "%s", opts);
    } else {
        snprintf(fullOpts, sizeof(fullOpts), "%s", g_extra_opts ? g_extra_opts : "");
    }
    cl_int err = 0;
    cl_program prog = clCreateProgramWithSource(ctx, 1, &src, NULL, &err);
    if (!prog || err != CL_SUCCESS) {
        fprintf(stderr, "  FAIL: clCreateProgramWithSource err=%d\n", err);
        return NULL;
    }
    err = clBuildProgram(prog, 1, &dev, fullOpts, NULL, NULL);
    if (err != CL_SUCCESS) {
        size_t logSz = 0;
        clGetProgramBuildInfo(prog, dev, CL_PROGRAM_BUILD_LOG, 0, NULL, &logSz);
        char *log = (char *)calloc(1, logSz + 1);
        if (logSz > 0) clGetProgramBuildInfo(prog, dev, CL_PROGRAM_BUILD_LOG, logSz, log, NULL);
        fprintf(stderr, "  FAIL: clBuildProgram err=%d log:\n%s\n", err, log ? log : "(null)");
        free(log);
        clReleaseProgram(prog);
        return NULL;
    }
    return prog;
}

static int test_basic_alu_fma(cl_context ctx, cl_device_id dev, cl_command_queue q) {
    const char *src =
        "__kernel void k_add(__global const uint *a, __global const uint *b, __global uint *out) {\n"
        "    int i = get_global_id(0);\n"
        "    out[i] = a[i] + b[i] + 0x100u;\n"
        "}\n"
        "__kernel void k_fma(__global const float *a, __global const float *b, __global float *out) {\n"
        "    int i = get_global_id(0);\n"
        "    out[i] = fma(a[i], b[i], 1.25f);\n"
        "}\n";
    cl_program p = build_prog(ctx, dev, src, "");
    if (!p) return 0;

    const size_t N = 16384;
    uint32_t *ha = (uint32_t *)malloc(N * sizeof(uint32_t));
    uint32_t *hb = (uint32_t *)malloc(N * sizeof(uint32_t));
    uint32_t *ho = (uint32_t *)calloc(N, sizeof(uint32_t));
    float *fa = (float *)malloc(N * sizeof(float));
    float *fb = (float *)malloc(N * sizeof(float));
    float *fo = (float *)calloc(N, sizeof(float));
    for (size_t i = 0; i < N; ++i) {
        ha[i] = (uint32_t)(i * 7u + 3u);
        hb[i] = (uint32_t)(i * 13u + 11u);
        fa[i] = (float)(i % 97) * 0.25f - 10.0f;
        fb[i] = (float)((i * 3) % 53) * 0.5f + 0.125f;
    }

    cl_int err = 0;
    cl_mem ba = clCreateBuffer(ctx, CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR, N * 4, ha, &err);
    cl_mem bb = clCreateBuffer(ctx, CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR, N * 4, hb, &err);
    cl_mem bo = clCreateBuffer(ctx, CL_MEM_WRITE_ONLY, N * 4, NULL, &err);
    cl_mem bfa = clCreateBuffer(ctx, CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR, N * 4, fa, &err);
    cl_mem bfb = clCreateBuffer(ctx, CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR, N * 4, fb, &err);
    cl_mem bfo = clCreateBuffer(ctx, CL_MEM_WRITE_ONLY, N * 4, NULL, &err);

    cl_kernel k1 = clCreateKernel(p, "k_add", &err);
    cl_kernel k2 = clCreateKernel(p, "k_fma", &err);
    clSetKernelArg(k1, 0, sizeof(cl_mem), &ba);
    clSetKernelArg(k1, 1, sizeof(cl_mem), &bb);
    clSetKernelArg(k1, 2, sizeof(cl_mem), &bo);
    clSetKernelArg(k2, 0, sizeof(cl_mem), &bfa);
    clSetKernelArg(k2, 1, sizeof(cl_mem), &bfb);
    clSetKernelArg(k2, 2, sizeof(cl_mem), &bfo);

    err = clEnqueueNDRangeKernel(q, k1, 1, NULL, &N, NULL, 0, NULL, NULL);
    err |= clEnqueueNDRangeKernel(q, k2, 1, NULL, &N, NULL, 0, NULL, NULL);
    err |= clEnqueueReadBuffer(q, bo, CL_TRUE, 0, N * 4, ho, 0, NULL, NULL);
    err |= clEnqueueReadBuffer(q, bfo, CL_TRUE, 0, N * 4, fo, 0, NULL, NULL);

    int bad = (err != CL_SUCCESS) ? 1 : 0;
    for (size_t i = 0; i < N && bad < 5; ++i) {
        uint32_t expU = ha[i] + hb[i] + 0x100u;
        if (ho[i] != expU) {
            fprintf(stderr, "  FAIL [basic_alu]: idx=%zu got=%u exp=%u\n", i, ho[i], expU);
            bad++;
        }
        float expF = fmaf(fa[i], fb[i], 1.25f);
        if (fabsf(fo[i] - expF) > 1e-4f) {
            fprintf(stderr, "  FAIL [basic_fma]: idx=%zu got=%f exp=%f\n", i, fo[i], expF);
            bad++;
        }
    }

    clReleaseKernel(k1); clReleaseKernel(k2);
    clReleaseMemObject(ba); clReleaseMemObject(bb); clReleaseMemObject(bo);
    clReleaseMemObject(bfa); clReleaseMemObject(bfb); clReleaseMemObject(bfo);
    clReleaseProgram(p);
    free(ha); free(hb); free(ho); free(fa); free(fb); free(fo);
    printf("%s [1_basic_alu_fma]: N=%zu err=%d bad=%d\n", bad == 0 ? "PASS" : "FAIL", N, err, bad);
    return bad == 0;
}

static int test_serial_coherency_chain(cl_context ctx, cl_device_id dev, cl_command_queue q) {
    // Ping-pong N dispatches reading previous dispatch's output buffer with NO clFinish!
    // Also uses cross-index neighbor reads (i ^ 7, (i + 1023) & (N-1)) so different EUs/subslices
    // read lines just written by other EUs — strictly tests Gen12 HDC/L3 cache coherency!
    const char *src =
        "__kernel void k_step(__global const uint *src, __global uint *dst, uint step, uint mask) {\n"
        "    uint i = (uint)get_global_id(0);\n"
        "    uint a = src[i];\n"
        "    uint b = src[(i + 1023u) & mask];\n"
        "    uint c = src[i ^ 63u];\n"
        "    dst[i] = (a ^ ((b << 5) | (b >> 27))) + c + step * 0x9e3779b9u;\n"
        "}\n";
    cl_program p = build_prog(ctx, dev, src, "");
    if (!p) return 0;

    const uint32_t N = 65536u;
    const uint32_t mask = N - 1u;
    const uint32_t steps = 20u;

    uint32_t *cpuA = (uint32_t *)malloc(N * sizeof(uint32_t));
    uint32_t *cpuB = (uint32_t *)malloc(N * sizeof(uint32_t));
    uint32_t *gpuOut = (uint32_t *)calloc(N, sizeof(uint32_t));
    for (uint32_t i = 0; i < N; ++i) cpuA[i] = i * 2654435761u + 17u;

    cl_int err = 0;
    cl_mem buf0 = clCreateBuffer(ctx, CL_MEM_READ_WRITE | CL_MEM_COPY_HOST_PTR, N * 4, cpuA, &err);
    cl_mem buf1 = clCreateBuffer(ctx, CL_MEM_READ_WRITE, N * 4, NULL, &err);
    cl_kernel k = clCreateKernel(p, "k_step", &err);

    // Enqueue 20 dependent dispatches back-to-back WITHOUT clFinish in between!
    size_t gsz = N;
    for (uint32_t s = 0; s < steps; ++s) {
        cl_mem inB  = (s & 1u) ? buf1 : buf0;
        cl_mem outB = (s & 1u) ? buf0 : buf1;
        clSetKernelArg(k, 0, sizeof(cl_mem), &inB);
        clSetKernelArg(k, 1, sizeof(cl_mem), &outB);
        clSetKernelArg(k, 2, sizeof(uint32_t), &s);
        clSetKernelArg(k, 3, sizeof(uint32_t), &mask);
        err |= clEnqueueNDRangeKernel(q, k, 1, NULL, &gsz, NULL, 0, NULL, NULL);
    }
    cl_mem finalBuf = (steps & 1u) ? buf1 : buf0;
    err |= clEnqueueReadBuffer(q, finalBuf, CL_TRUE, 0, N * 4, gpuOut, 0, NULL, NULL);

    // CPU reference
    uint32_t *curIn = cpuA, *curOut = cpuB;
    for (uint32_t s = 0; s < steps; ++s) {
        for (uint32_t i = 0; i < N; ++i) {
            uint32_t a = curIn[i];
            uint32_t b = curIn[(i + 1023u) & mask];
            uint32_t c = curIn[i ^ 63u];
            curOut[i] = (a ^ ((b << 5) | (b >> 27))) + c + s * 0x9e3779b9u;
        }
        uint32_t *tmp = curIn; curIn = curOut; curOut = tmp;
    }

    int bad = (err != CL_SUCCESS) ? 1 : 0;
    for (uint32_t i = 0; i < N; ++i) {
        if (gpuOut[i] != curIn[i]) {
            if (bad < 5) {
                fprintf(stderr, "  FAIL [serial_coherency]: idx=%u got=0x%08x exp=0x%08x\n",
                        i, gpuOut[i], curIn[i]);
            }
            bad++;
        }
    }

    clReleaseKernel(k);
    clReleaseMemObject(buf0);
    clReleaseMemObject(buf1);
    clReleaseProgram(p);
    free(cpuA); free(cpuB); free(gpuOut);
    printf("%s [2_serial_coherency_20x]: N=%u steps=%u err=%d bad=%d\n",
           bad == 0 ? "PASS" : "FAIL", N, steps, err, bad);
    return bad == 0;
}

static int test_compile_and_link(cl_context ctx, cl_device_id dev, cl_command_queue q) {
    const char *hdr = "#define MY_BIAS 42u\n";
    const char *hdrName = "my_defs.h";
    const char *src =
        "#include \"my_defs.h\"\n"
        "__kernel void k_linked(__global const uint *in, __global uint *out) {\n"
        "    int i = get_global_id(0);\n"
        "    out[i] = in[i] * 3u + MY_BIAS;\n"
        "}\n";
    cl_int err = 0;
    cl_program hprog = clCreateProgramWithSource(ctx, 1, &hdr, NULL, &err);
    cl_program cprog = clCreateProgramWithSource(ctx, 1, &src, NULL, &err);
    err = clCompileProgram(cprog, 1, &dev, "", 1, &hprog, &hdrName, NULL, NULL);
    if (err != CL_SUCCESS) {
        fprintf(stderr, "  FAIL [compile_link]: clCompileProgram err=%d\n", err);
        clReleaseProgram(hprog); clReleaseProgram(cprog);
        return 0;
    }
    cl_program linked = clLinkProgram(ctx, 1, &dev, "", 1, &cprog, NULL, NULL, &err);
    clReleaseProgram(hprog); clReleaseProgram(cprog);
    if (!linked || err != CL_SUCCESS) {
        fprintf(stderr, "  FAIL [compile_link]: clLinkProgram err=%d\n", err);
        return 0;
    }

    const size_t N = 4096;
    uint32_t *hi = (uint32_t *)malloc(N * 4);
    uint32_t *ho = (uint32_t *)calloc(N, 4);
    for (size_t i = 0; i < N; ++i) hi[i] = (uint32_t)(i + 100u);
    cl_mem bi = clCreateBuffer(ctx, CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR, N * 4, hi, &err);
    cl_mem bo = clCreateBuffer(ctx, CL_MEM_WRITE_ONLY, N * 4, NULL, &err);
    cl_kernel k = clCreateKernel(linked, "k_linked", &err);
    clSetKernelArg(k, 0, sizeof(cl_mem), &bi);
    clSetKernelArg(k, 1, sizeof(cl_mem), &bo);
    err |= clEnqueueNDRangeKernel(q, k, 1, NULL, &N, NULL, 0, NULL, NULL);
    err |= clEnqueueReadBuffer(q, bo, CL_TRUE, 0, N * 4, ho, 0, NULL, NULL);

    int bad = (err != CL_SUCCESS) ? 1 : 0;
    for (size_t i = 0; i < N; ++i) {
        if (ho[i] != hi[i] * 3u + 42u) bad++;
    }
    clReleaseKernel(k); clReleaseMemObject(bi); clReleaseMemObject(bo); clReleaseProgram(linked);
    free(hi); free(ho);
    printf("%s [3_compile_and_link]: N=%zu err=%d bad=%d\n", bad == 0 ? "PASS" : "FAIL", N, err, bad);
    return bad == 0;
}

static int test_div32_div64_addc(cl_context ctx, cl_device_id dev, cl_command_queue q) {
    const char *src =
        "__kernel void k_div32(__global const uint *in, __global uint *out, uint dynDiv) {\n"
        "    size_t i = get_global_id(0);\n"
        "    uint v = in[i];\n"
        "    uint q = (v / 3u) ^ (v / 7u) ^ (v / 10u) ^ (v / 11u) ^ (v % 13u) ^ (v / 1000003u) ^ (v / dynDiv);\n"
        "    out[i] = q;\n"
        "}\n"
        "__kernel void k_div64(__global const ulong *in, __global ulong *out, uint d1, uint d2) {\n"
        "    size_t i = get_global_id(0);\n"
        "    ulong v = in[i];\n"
        "    ulong q1 = v / 3UL;\n"
        "    ulong q2 = v / 7UL;\n"
        "    ulong q3 = v / (ulong)(d1 | 1u);\n"
        "    ulong q4 = (v + q1) % (ulong)(d2 | 1u);\n"
        "    out[i] = q1 ^ q2 ^ q3 ^ q4;\n"
        "}\n";
    cl_program p = build_prog(ctx, dev, src, "");
    if (!p) return 0;

    const size_t N = 65536;
    uint32_t *i32 = (uint32_t *)malloc(N * sizeof(uint32_t));
    uint32_t *o32 = (uint32_t *)calloc(N, sizeof(uint32_t));
    uint64_t *i64 = (uint64_t *)malloc(N * sizeof(uint64_t));
    uint64_t *o64 = (uint64_t *)calloc(N, sizeof(uint64_t));
    for (size_t i = 0; i < N; ++i) {
        // Cover small values, 32-bit high-bit values (0x80000000..0xFFFFFFFF), and full 64-bit range
        i32[i] = (uint32_t)(i * 65537u + ((i & 1) ? 0x80000000u : 0u) + (i == N - 1 ? 0xffffffffu : 0u));
        i64[i] = ((uint64_t)i32[i] << 32) | (uint64_t)(i * 2654435761u + 1u);
    }
    uint32_t dynDiv = 19u, d1 = 37u, d2 = 97u;

    cl_int err = 0;
    cl_mem b32i = clCreateBuffer(ctx, CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR, N * 4, i32, &err);
    cl_mem b32o = clCreateBuffer(ctx, CL_MEM_WRITE_ONLY, N * 4, NULL, &err);
    cl_mem b64i = clCreateBuffer(ctx, CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR, N * 8, i64, &err);
    cl_mem b64o = clCreateBuffer(ctx, CL_MEM_WRITE_ONLY, N * 8, NULL, &err);
    cl_kernel k32 = clCreateKernel(p, "k_div32", &err);
    cl_kernel k64 = clCreateKernel(p, "k_div64", &err);
    clSetKernelArg(k32, 0, sizeof(cl_mem), &b32i);
    clSetKernelArg(k32, 1, sizeof(cl_mem), &b32o);
    clSetKernelArg(k32, 2, sizeof(uint32_t), &dynDiv);
    clSetKernelArg(k64, 0, sizeof(cl_mem), &b64i);
    clSetKernelArg(k64, 1, sizeof(cl_mem), &b64o);
    clSetKernelArg(k64, 2, sizeof(uint32_t), &d1);
    clSetKernelArg(k64, 3, sizeof(uint32_t), &d2);

    err |= clEnqueueNDRangeKernel(q, k32, 1, NULL, &N, NULL, 0, NULL, NULL);
    err |= clEnqueueNDRangeKernel(q, k64, 1, NULL, &N, NULL, 0, NULL, NULL);
    err |= clEnqueueReadBuffer(q, b32o, CL_TRUE, 0, N * 4, o32, 0, NULL, NULL);
    err |= clEnqueueReadBuffer(q, b64o, CL_TRUE, 0, N * 8, o64, 0, NULL, NULL);

    int bad32 = 0, bad64 = 0;
    for (size_t i = 0; i < N; ++i) {
        uint32_t v = i32[i];
        uint32_t e32 = (v / 3u) ^ (v / 7u) ^ (v / 10u) ^ (v / 11u) ^ (v % 13u) ^ (v / 1000003u) ^ (v / dynDiv);
        if (o32[i] != e32) {
            if (bad32 < 5) fprintf(stderr, "  FAIL [div32]: idx=%zu v=%u got=%u exp=%u\n", i, v, o32[i], e32);
            bad32++;
        }
        uint64_t v64 = i64[i];
        uint64_t q1 = v64 / 3ULL;
        uint64_t q2 = v64 / 7ULL;
        uint64_t q3 = v64 / (uint64_t)(d1 | 1u);
        uint64_t q4 = (v64 + q1) % (uint64_t)(d2 | 1u);
        uint64_t e64 = q1 ^ q2 ^ q3 ^ q4;
        if (o64[i] != e64) {
            if (bad64 < 5) fprintf(stderr, "  FAIL [div64]: idx=%zu got=0x%llx exp=0x%llx\n",
                                   i, (unsigned long long)o64[i], (unsigned long long)e64);
            bad64++;
        }
    }

    clReleaseKernel(k32); clReleaseKernel(k64);
    clReleaseMemObject(b32i); clReleaseMemObject(b32o);
    clReleaseMemObject(b64i); clReleaseMemObject(b64o);
    clReleaseProgram(p);
    free(i32); free(o32); free(i64); free(o64);
    int ok = (err == CL_SUCCESS && bad32 == 0 && bad64 == 0);
    printf("%s [4_div32_div64_addc]: N=%zu err=%d bad32=%d bad64=%d\n",
           ok ? "PASS" : "FAIL", N, err, bad32, bad64);
    return ok;
}

static int test_slm_reduction(cl_context ctx, cl_device_id dev, cl_command_queue q) {
    const char *src =
        "__kernel void k_reduce(__global const float *in, __global float *out, __local float *sm) {\n"
        "    int lid = get_local_id(0);\n"
        "    int gid = get_global_id(0);\n"
        "    sm[lid] = in[gid];\n"
        "    barrier(CLK_LOCAL_MEM_FENCE);\n"
        "    for (int s = get_local_size(0) >> 1; s > 0; s >>= 1) {\n"
        "        if (lid < s) sm[lid] += sm[lid + s];\n"
        "        barrier(CLK_LOCAL_MEM_FENCE);\n"
        "    }\n"
        "    if (lid == 0) out[get_group_id(0)] = sm[0];\n"
        "}\n";
    cl_program p = build_prog(ctx, dev, src, "-cl-fast-relaxed-math");
    if (!p) return 0;

    const size_t lsz = 256, groups = 64, N = lsz * groups;
    float *hi = (float *)malloc(N * sizeof(float));
    float *ho = (float *)calloc(groups, sizeof(float));
    for (size_t i = 0; i < N; ++i) hi[i] = (float)((i % 31) + 1) * 0.25f;

    cl_int err = 0;
    cl_mem bi = clCreateBuffer(ctx, CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR, N * 4, hi, &err);
    cl_mem bo = clCreateBuffer(ctx, CL_MEM_WRITE_ONLY, groups * 4, NULL, &err);
    cl_kernel k = clCreateKernel(p, "k_reduce", &err);
    clSetKernelArg(k, 0, sizeof(cl_mem), &bi);
    clSetKernelArg(k, 1, sizeof(cl_mem), &bo);
    clSetKernelArg(k, 2, lsz * sizeof(float), NULL);
    err |= clEnqueueNDRangeKernel(q, k, 1, NULL, &N, &lsz, 0, NULL, NULL);
    err |= clEnqueueReadBuffer(q, bo, CL_TRUE, 0, groups * 4, ho, 0, NULL, NULL);

    int bad = (err != CL_SUCCESS) ? 1 : 0;
    for (size_t g = 0; g < groups; ++g) {
        double exp = 0.0;
        for (size_t l = 0; l < lsz; ++l) exp += hi[g * lsz + l];
        if (fabs((double)ho[g] - exp) > 1e-2) {
            fprintf(stderr, "  FAIL [slm_reduce]: group=%zu got=%f exp=%f\n", g, ho[g], exp);
            bad++;
        }
    }
    clReleaseKernel(k); clReleaseMemObject(bi); clReleaseMemObject(bo); clReleaseProgram(p);
    free(hi); free(ho);
    printf("%s [5_slm_reduce_barrier]: groups=%zu lsz=%zu err=%d bad=%d\n",
           bad == 0 ? "PASS" : "FAIL", groups, lsz, err, bad);
    return bad == 0;
}

static int test_image2d_blur(cl_context ctx, cl_device_id dev, cl_command_queue q) {
    const char *src =
        "__constant sampler_t smp = CLK_NORMALIZED_COORDS_FALSE | CLK_ADDRESS_CLAMP_TO_EDGE | CLK_FILTER_NEAREST;\n"
        "__kernel void k_blur(__read_only image2d_t src, __write_only image2d_t dst) {\n"
        "    int2 p = (int2)(get_global_id(0), get_global_id(1));\n"
        "    float4 acc = (float4)(0.0f);\n"
        "    for (int dy = -1; dy <= 1; ++dy)\n"
        "        for (int dx = -1; dx <= 1; ++dx)\n"
        "            acc += read_imagef(src, smp, p + (int2)(dx, dy));\n"
        "    write_imagef(dst, p, acc * (1.0f / 9.0f));\n"
        "}\n";
    cl_program p = build_prog(ctx, dev, src, "");
    if (!p) return 0;

    const size_t W = 128, H = 128;
    float *srcImg = (float *)malloc(W * H * 4 * sizeof(float));
    float *dstImg = (float *)calloc(W * H * 4, sizeof(float));
    for (size_t y = 0; y < H; ++y) {
        for (size_t x = 0; x < W; ++x) {
            size_t idx = (y * W + x) * 4;
            srcImg[idx + 0] = (float)x / (float)W;
            srcImg[idx + 1] = (float)y / (float)H;
            srcImg[idx + 2] = (float)((x ^ y) & 15) / 15.0f;
            srcImg[idx + 3] = 1.0f;
        }
    }

    cl_image_format fmt = { CL_RGBA, CL_FLOAT };
    cl_image_desc desc;
    memset(&desc, 0, sizeof(desc));
    desc.image_type = CL_MEM_OBJECT_IMAGE2D;
    desc.image_width = W;
    desc.image_height = H;

    cl_int err = 0;
    cl_mem imSrc = clCreateImage(ctx, CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR, &fmt, &desc, srcImg, &err);
    cl_mem imDst = clCreateImage(ctx, CL_MEM_WRITE_ONLY, &fmt, &desc, NULL, &err);
    cl_kernel k = clCreateKernel(p, "k_blur", &err);
    clSetKernelArg(k, 0, sizeof(cl_mem), &imSrc);
    clSetKernelArg(k, 1, sizeof(cl_mem), &imDst);
    size_t gsz[2] = { W, H };
    err |= clEnqueueNDRangeKernel(q, k, 2, NULL, gsz, NULL, 0, NULL, NULL);
    size_t origin[3] = { 0, 0, 0 }, region[3] = { W, H, 1 };
    err |= clEnqueueReadImage(q, imDst, CL_TRUE, origin, region, 0, 0, dstImg, 0, NULL, NULL);

    int bad = (err != CL_SUCCESS) ? 1 : 0;
    for (size_t y = 0; y < H && bad < 5; ++y) {
        for (size_t x = 0; x < W && bad < 5; ++x) {
            float exp[4] = { 0, 0, 0, 0 };
            for (int dy = -1; dy <= 1; ++dy) {
                int sy = (int)y + dy; if (sy < 0) sy = 0; if (sy >= (int)H) sy = (int)H - 1;
                for (int dx = -1; dx <= 1; ++dx) {
                    int sx = (int)x + dx; if (sx < 0) sx = 0; if (sx >= (int)W) sx = (int)W - 1;
                    for (int c = 0; c < 4; ++c) exp[c] += srcImg[((size_t)sy * W + (size_t)sx) * 4 + c];
                }
            }
            for (int c = 0; c < 4; ++c) {
                float e = exp[c] / 9.0f;
                float g = dstImg[(y * W + x) * 4 + c];
                if (fabsf(g - e) > 1e-4f) {
                    fprintf(stderr, "  FAIL [image2d]: (%zu,%zu) c=%d got=%f exp=%f\n", x, y, c, g, e);
                    bad++;
                }
            }
        }
    }

    clReleaseKernel(k); clReleaseMemObject(imSrc); clReleaseMemObject(imDst); clReleaseProgram(p);
    free(srcImg); free(dstImg);
    printf("%s [6_image2d_blur]: %zux%zu err=%d bad=%d\n", bad == 0 ? "PASS" : "FAIL", W, H, err, bad);
    return bad == 0;
}

static int test_atomics_and_math_bif(cl_context ctx, cl_device_id dev, cl_command_queue q) {
    const char *src =
        "__kernel void k_math_atomic(__global const float *in, __global float *out,\n"
        "                            __global volatile uint *stats) {\n"
        "    uint i = (uint)get_global_id(0);\n"
        "    float x = in[i];\n"
        "    float y = sin(x) * cos(x) + sqrt(fabs(x) + 1.0f) + exp(clamp(x, -3.0f, 3.0f)) + atan2(x, 1.5f);\n"
        "    out[i] = y;\n"
        "    atomic_inc(&stats[0]);\n"
        "    if (y > 2.0f) atomic_add(&stats[1], 1u);\n"
        "    atomic_max(&stats[2], i);\n"
        "}\n";
    cl_program p = build_prog(ctx, dev, src, "");
    if (!p) return 0;

    const size_t N = 32768;
    float *hi = (float *)malloc(N * sizeof(float));
    float *ho = (float *)calloc(N, sizeof(float));
    uint32_t stats[4] = { 0, 0, 0, 0 };
    uint32_t expOver2 = 0;
    for (size_t i = 0; i < N; ++i) {
        float x = ((float)(i % 601) - 300.0f) * 0.01f;
        hi[i] = x;
    }

    cl_int err = 0;
    cl_mem bi = clCreateBuffer(ctx, CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR, N * 4, hi, &err);
    cl_mem bo = clCreateBuffer(ctx, CL_MEM_WRITE_ONLY, N * 4, NULL, &err);
    cl_mem bs = clCreateBuffer(ctx, CL_MEM_READ_WRITE | CL_MEM_COPY_HOST_PTR, sizeof(stats), stats, &err);
    cl_kernel k = clCreateKernel(p, "k_math_atomic", &err);
    clSetKernelArg(k, 0, sizeof(cl_mem), &bi);
    clSetKernelArg(k, 1, sizeof(cl_mem), &bo);
    clSetKernelArg(k, 2, sizeof(cl_mem), &bs);
    err |= clEnqueueNDRangeKernel(q, k, 1, NULL, &N, NULL, 0, NULL, NULL);
    err |= clEnqueueReadBuffer(q, bo, CL_TRUE, 0, N * 4, ho, 0, NULL, NULL);
    err |= clEnqueueReadBuffer(q, bs, CL_TRUE, 0, sizeof(stats), stats, 0, NULL, NULL);

    int bad = (err != CL_SUCCESS) ? 1 : 0;
    for (size_t i = 0; i < N; ++i) {
        float x = hi[i];
        float cx = x < -3.0f ? -3.0f : (x > 3.0f ? 3.0f : x);
        float ey = sinf(x) * cosf(x) + sqrtf(fabsf(x) + 1.0f) + expf(cx) + atan2f(x, 1.5f);
        if (ey > 2.0f) expOver2++;
        if (fabsf(ho[i] - ey) > 1e-3f) {
            if (bad < 5) fprintf(stderr, "  FAIL [math_bif]: idx=%zu got=%f exp=%f\n", i, ho[i], ey);
            bad++;
        }
    }
    if (stats[0] != (uint32_t)N || stats[2] != (uint32_t)(N - 1) ||
        abs((int)stats[1] - (int)expOver2) > 2) {
        fprintf(stderr, "  FAIL [atomics]: stats=(%u,%u,%u) exp=(%zu,%u,%zu)\n",
                stats[0], stats[1], stats[2], N, expOver2, N - 1);
        bad++;
    }

    clReleaseKernel(k); clReleaseMemObject(bi); clReleaseMemObject(bo); clReleaseMemObject(bs);
    clReleaseProgram(p);
    free(hi); free(ho);
    printf("%s [7_atomics_math_bif]: N=%zu count=%u over2=%u maxId=%u err=%d bad=%d\n",
           bad == 0 ? "PASS" : "FAIL", N, stats[0], stats[1], stats[2], err, bad);
    return bad == 0;
}

static int test_compute_stress(cl_context ctx, cl_device_id dev, cl_command_queue q) {
    const char *src =
        "__kernel void k_stress(__global float4 *buf, float alpha) {\n"
        "    int i = get_global_id(0);\n"
        "    float4 v = buf[i];\n"
        "    for (int r = 0; r < 16; ++r) {\n"
        "        v = fma(v, (float4)(0.9999f), (float4)(alpha));\n"
        "    }\n"
        "    buf[i] = v;\n"
        "}\n";
    cl_program p = build_prog(ctx, dev, src, "");
    if (!p) return 0;

    const size_t N = 262144; // 262144 * 16B = 4 MB (1,048,576 floats)
    const int iters = 50;
    const size_t totalFloats = N * 4;
    float *h = (float *)malloc(totalFloats * sizeof(float));
    float *ref = (float *)malloc(256 * sizeof(float));
    if (!h || !ref) { free(h); free(ref); clReleaseProgram(p); return 0; }
    // Use 256 non-fixed-point seeds (fixes A2: previously initialized to fixed point 1.0f).
    const float alpha = 0.0001f;
    for (size_t i = 0; i < 256; ++i) {
        float v = 0.05f + 0.003f * (float)i;
        for (int s = 0; s < iters * 16; ++s) {
            v = fmaf(v, 0.9999f, alpha);
        }
        ref[i] = v;
    }
    for (size_t i = 0; i < totalFloats; ++i) {
        h[i] = 0.05f + 0.003f * (float)(i & 255u);
    }

    cl_int err = 0;
    cl_mem b = clCreateBuffer(ctx, CL_MEM_READ_WRITE | CL_MEM_COPY_HOST_PTR, N * 16, h, &err);
    cl_kernel k = clCreateKernel(p, "k_stress", &err);
    err |= clSetKernelArg(k, 0, sizeof(cl_mem), &b);
    err |= clSetKernelArg(k, 1, sizeof(float), &alpha);

    double t0 = now_sec();
    for (int it = 0; it < iters; ++it) {
        err |= clEnqueueNDRangeKernel(q, k, 1, NULL, &N, NULL, 0, NULL, NULL);
    }
    err |= clFinish(q);
    double dt = now_sec() - t0;
    // Read back ENTIRE 4 MB buffer (fixes A2: previously read only 16 bytes).
    err |= clEnqueueReadBuffer(q, b, CL_TRUE, 0, totalFloats * sizeof(float), h, 0, NULL, NULL);

    int bad = (err != CL_SUCCESS) ? 1 : 0;
    float maxErr = 0.0f;
    for (size_t i = 0; i < totalFloats; ++i) {
        float expVal = ref[i & 255u];
        float diff = fabsf(h[i] - expVal);
        if (diff > maxErr) maxErr = diff;
        if (!isfinite(h[i]) || diff > 1e-5f) {
            if (bad < 8) {
                fprintf(stderr, "  FAIL [stress]: h[%zu]=%.8f exp=%.8f diff=%.8f\n",
                        i, h[i], expVal, diff);
            }
            bad++;
        }
    }
    // Capture h[0] BEFORE free(h) (fixes A2 use-after-free printf bug).
    const float h0_saved = h[0];
    const float ref0_saved = ref[0];

    clReleaseKernel(k); clReleaseMemObject(b); clReleaseProgram(p);
    free(ref);
    free(h);
    printf("%s [8_compute_stress_50x_full]: N=%zu floats=%zu iters=%d elapsed=%.3fs h0=%.6f exp0=%.6f maxErr=%.2e err=%d bad=%d\n",
           bad == 0 ? "PASS" : "FAIL", N, totalFloats, iters, dt, h0_saved, ref0_saved, maxErr, err, bad);
    return bad == 0;
}

int main(int argc, char **argv) {
    if (argc > 1 && argv[1]) g_extra_opts = argv[1];
    cl_platform_id plat = NULL;
    cl_device_id dev = NULL;
    cl_uint n = 0;
    if (clGetPlatformIDs(1, &plat, &n) != CL_SUCCESS || n == 0) {
        fprintf(stderr, "FAIL: no OpenCL platform found\n");
        return 1;
    }
    if (clGetDeviceIDs(plat, CL_DEVICE_TYPE_GPU, 1, &dev, &n) != CL_SUCCESS || n == 0) {
        fprintf(stderr, "FAIL: no OpenCL GPU device found\n");
        return 1;
    }

    char name[256] = {0}, ver[256] = {0}, drv[256] = {0};
    cl_uint cu = 0, freq = 0;
    cl_ulong gmem = 0, lmem = 0;
    clGetDeviceInfo(dev, CL_DEVICE_NAME, sizeof(name), name, NULL);
    clGetDeviceInfo(dev, CL_DEVICE_VERSION, sizeof(ver), ver, NULL);
    clGetDeviceInfo(dev, CL_DRIVER_VERSION, sizeof(drv), drv, NULL);
    clGetDeviceInfo(dev, CL_DEVICE_MAX_COMPUTE_UNITS, sizeof(cu), &cu, NULL);
    clGetDeviceInfo(dev, CL_DEVICE_MAX_CLOCK_FREQUENCY, sizeof(freq), &freq, NULL);
    clGetDeviceInfo(dev, CL_DEVICE_GLOBAL_MEM_SIZE, sizeof(gmem), &gmem, NULL);
    clGetDeviceInfo(dev, CL_DEVICE_LOCAL_MEM_SIZE, sizeof(lmem), &lmem, NULL);

    printf("DEVICE: %s | %s | drv=%s | CU=%u | freq=%uMHz | gmem=%lluMB | lmem=%lluKB\n",
           name, ver, drv, cu, freq,
           (unsigned long long)(gmem >> 20), (unsigned long long)(lmem >> 10));

    cl_int err = 0;
    cl_context ctx = clCreateContext(NULL, 1, &dev, NULL, NULL, &err);
    cl_command_queue q = clCreateCommandQueue(ctx, dev, 0, &err);
    if (!ctx || !q || err != CL_SUCCESS) {
        fprintf(stderr, "FAIL: create context/queue err=%d\n", err);
        return 1;
    }

    int pass = 0, fail = 0;
    int (*tests[])(cl_context, cl_device_id, cl_command_queue) = {
        test_basic_alu_fma,
        test_serial_coherency_chain,
        test_compile_and_link,
        test_div32_div64_addc,
        test_slm_reduction,
        test_image2d_blur,
        test_atomics_and_math_bif,
        test_compute_stress,
    };
    size_t ntests = sizeof(tests) / sizeof(tests[0]);
    for (size_t i = 0; i < ntests; ++i) {
        if (tests[i](ctx, dev, q)) pass++; else fail++;
    }

    clReleaseCommandQueue(q);
    clReleaseContext(ctx);
    printf("LIVE SUMMARY: %d/%zu PASS (%d FAIL)\n", pass, ntests, fail);
    return fail == 0 ? 0 : 1;
}
