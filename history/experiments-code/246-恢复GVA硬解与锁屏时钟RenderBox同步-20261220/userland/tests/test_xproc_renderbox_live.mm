// Live dual-process priority-inversion A/B test reproducing loginwindow RenderBox 'l10r' IOSurface
// vs high-priority WindowServer compositing race (30 iterations, 10-bit BGR10A2Unorm 'l10r').
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOSurface/IOSurface.h>
#import <mach/mach.h>
#import <dlfcn.h>
#import <stdio.h>
#import <stdlib.h>
#import <stdint.h>
#import <string.h>
#import <unistd.h>
#import <sys/socket.h>
#import <sys/wait.h>

static NSString *const kShaderSrc = @R"(
#include <metal_stdlib>
using namespace metal;
struct VOut { float4 pos [[position]]; };
vertex VOut vtx(uint vid [[vertex_id]]) {
    float2 p[3] = { float2(-1.0, -1.0), float2(3.0, -1.0), float2(-1.0, 3.0) };
    VOut o; o.pos = float4(p[vid], 0.0, 1.0); return o;
}
fragment float4 frag_heavy(VOut in [[stage_in]], constant uint &frame [[buffer(0)]]) {
    float acc = 0.0;
    float2 uv = in.pos.xy * 0.001;
    for (int i = 0; i < 64; i++) {
        acc += sin(uv.x * float(i + 1) + float(frame) * 0.13) * cos(uv.y * float(i + 1));
    }
    float c = (frame & 1) ? 0.90 : 0.60;
    return float4(c + acc * 1e-6, c, c, 1.0);
}
)";

typedef void (*get_v410_fn)(uint64_t *, uint64_t *);

static int run_child_reader(int sockfd, int iters) {
    @autoreleasepool {
        int bad = 0, full_black = 0;
        for (int i = 0; i < iters; i++) {
            struct { uint32_t sid; uint32_t frame; } msg = {0, 0};
            if (read(sockfd, &msg, sizeof(msg)) != (ssize_t)sizeof(msg)) return 3;
            IOSurfaceRef surf = IOSurfaceLookup(msg.sid);
            if (!surf) { bad++; uint32_t ack = 1; (void)write(sockfd, &ack, 4); continue; }
            // Direct cross-process read of the 'l10r' IOSurface immediately after producer commit()
            // (reproduces high-priority WindowServer sampling before normal-priority RenderBox GPU finishes).
            IOSurfaceLock(surf, kIOSurfaceLockReadOnly, NULL);
            const uint8_t *base = (const uint8_t *)IOSurfaceGetBaseAddress(surf);
            size_t bpr = IOSurfaceGetBytesPerRow(surf);
            uint32_t px = *(const uint32_t *)(base + 512 * bpr + 512 * 4);
            IOSurfaceUnlock(surf, kIOSurfaceLockReadOnly, NULL);

            // BGR10A2Unorm: bits[9:0]=B, bits[19:10]=G, bits[29:20]=R, bits[31:30]=A
            uint32_t b10 = px & 0x3FFu;
            uint32_t g10 = (px >> 10) & 0x3FFu;
            uint32_t r10 = (px >> 20) & 0x3FFu;
            uint32_t exp = (msg.frame & 1) ? 921u : 614u; // ~0.90*1023 or ~0.60*1023
            if (r10 == 0 && g10 == 0 && b10 == 0) { bad++; full_black++; }
            else if (abs((int)r10 - (int)exp) > 40 || abs((int)g10 - (int)exp) > 40) { bad++; }
            CFRelease(surf);
            uint32_t ack = 1;
            (void)write(sockfd, &ack, 4);
        }
        printf("xproc_renderbox_l10r: bad=%d/%d full_black=%d/%d\n", bad, iters, full_black, iters);
        fflush(stdout);
        return bad == 0 ? 0 : 10;
    }
}

int main(int argc, char **argv) {
    int expect_clean = (argc > 1 && strcmp(argv[1], "--expect-clean") == 0);
    const int iters = 30;
    int sv[2];
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, sv) != 0) return 2;
    pid_t pid = fork();
    if (pid == 0) {
        close(sv[0]);
        // Child simulates WindowServer (no v9hdr10sync interference)
        setenv("V9HDR10_SYNC_DISABLE", "1", 1);
        unsetenv("V9HDR10_V410_FORCE");
        unsetenv("DYLD_INSERT_LIBRARIES");
        _exit(run_child_reader(sv[1], iters));
    }
    close(sv[1]);

    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) return 2;
        NSError *err = nil;
        id<MTLLibrary> lib = [dev newLibraryWithSource:kShaderSrc options:nil error:&err];
        if (!lib) { fprintf(stderr, "shader err: %s\n", err.description.UTF8String); return 3; }
        MTLRenderPipelineDescriptor *pd = [MTLRenderPipelineDescriptor new];
        pd.vertexFunction = [lib newFunctionWithName:@"vtx"];
        pd.fragmentFunction = [lib newFunctionWithName:@"frag_heavy"];
        pd.colorAttachments[0].pixelFormat = MTLPixelFormatBGR10A2Unorm;
        id<MTLRenderPipelineState> pso = [dev newRenderPipelineStateWithDescriptor:pd error:&err];
        if (!pso) { fprintf(stderr, "pso err: %s\n", err.description.UTF8String); return 4; }

        // Exact queue label used by macOS 26 Tahoe Lock Screen Liquid Glass clock (LUI2GlassTextView)
        id<MTLCommandQueue> qRB = [dev newCommandQueue];
        qRB.label = @"RenderBox";

        // Allocate fresh 1024x1024 'l10r' IOSurface each iteration (just like RenderBox glyph updates!)
        for (int i = 0; i < iters; i++) {
            NSDictionary *props = @{
                (id)kIOSurfaceWidth: @(1024),
                (id)kIOSurfaceHeight: @(1024),
                (id)kIOSurfaceBytesPerElement: @(4),
                (id)kIOSurfacePixelFormat: @(0x6c313072u), // 'l10r'
                (id)kIOSurfaceIsGlobal: @YES,
            };
            IOSurfaceRef surf = IOSurfaceCreate((__bridge CFDictionaryRef)props);
            MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGR10A2Unorm
                                                                                          width:1024 height:1024 mipmapped:NO];
            td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
            id<MTLTexture> tex = [dev newTextureWithDescriptor:td iosurface:surf plane:0];

            id<MTLCommandBuffer> cb = [qRB commandBuffer];
            MTLRenderPassDescriptor *rpd = [MTLRenderPassDescriptor renderPassDescriptor];
            rpd.colorAttachments[0].texture = tex;
            rpd.colorAttachments[0].loadAction = MTLLoadActionClear;
            rpd.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 0);
            rpd.colorAttachments[0].storeAction = MTLStoreActionStore;
            id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
            [enc setRenderPipelineState:pso];
            uint32_t frame = (uint32_t)(i + 1);
            [enc setFragmentBytes:&frame length:sizeof(frame) atIndex:0];
            [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
            [enc endEncoding];
            // Exactly like RenderBox: commit WITHOUT waitUntilScheduled / waitUntilCompleted!
            [cb commit];

            struct { uint32_t sid; uint32_t frame; } msg = { IOSurfaceGetID(surf), frame };
            (void)write(sv[0], &msg, sizeof(msg));
            uint32_t ack = 0;
            (void)read(sv[0], &ack, 4);
            CFRelease(surf);
        }

        get_v410_fn fv410 = (get_v410_fn)dlsym(RTLD_DEFAULT, "v9hdr10sync_get_v410_stats");
        uint64_t rbw = 0, rbs = 0;
        if (fv410) fv410(&rbw, &rbs);
        printf("producer_stats: has_v410=%d rb_w=%llu rb_sk=%llu\n",
               fv410 != NULL ? 1 : 0, (unsigned long long)rbw, (unsigned long long)rbs);
        fflush(stdout);
    }

    int st = 0;
    waitpid(pid, &st, 0);
    int rc = WIFEXITED(st) ? WEXITSTATUS(st) : 99;
    if (expect_clean && rc != 0) return rc;
    return 0;
}
