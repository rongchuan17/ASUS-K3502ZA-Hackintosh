/* Live 2-process GPU priority-inversion CALayer/CATransaction cross-process IOSurface race
 * & deadlock-safety verification for v9hdr10sync v4.8.
 *
 * Tests exact Chromium/Codex SkiaGraphite (Dawn Metal) patterns on real AppleIntelTGLGraphicsMTLDriver:
 *   Mode 0: 'BGRA' 2880x1500 sRGB TextureView RenderPass + encodeSignalEvent + [CATransaction begin..setContents..commit]
 *   Mode 1: 'RGBA' 1920x1080 Compute ShaderWrite + [CATransaction begin..setContents..commit]
 *   Mode 2: 'RGhA' 1920x1080 Blit copyFromTexture + setContentsChanged + [CATransaction begin..commit]
 *   Mode 3: 'BGRA' 2880x1500 RenderPass + implicit [layer setContents:] (outside explicit CATransaction)
 *   Deadlock check: real Metal encodeWaitForEvent (unsignaled) -> must skip immediately (<50ms, 0 timeout)
 *   Compositor check (--check-compositor): WindowServer/loginwindow mode -> calayer_installed == 0
 */
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOSurface/IOSurface.h>
#import <QuartzCore/QuartzCore.h>
#import <objc/message.h>
#include <dlfcn.h>
#include <math.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

typedef void (*GetCalayerStatsFn)(uint64_t *waits, uint64_t *timeouts, uint64_t *skips, int *installed);

static GetCalayerStatsFn resolve_calayer_stats_fn(void) {
    GetCalayerStatsFn fn = (GetCalayerStatsFn)dlsym(RTLD_DEFAULT, "v9hdr10sync_get_calayer_stats");
    if (!fn) {
        void *h = dlopen("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib", RTLD_LAZY | RTLD_NOLOAD);
        if (h) fn = (GetCalayerStatsFn)dlsym(h, "v9hdr10sync_get_calayer_stats");
    }
    return fn;
}

static uint64_t now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_UPTIME_RAW, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

static NSString *kSrc = @
"#include <metal_stdlib>\n"
"using namespace metal;\n"
"struct VOut { float4 pos [[position]]; float2 uv; };\n"
"vertex VOut vs(uint vid [[vertex_id]]) {\n"
"  float2 p[6] = { {-1,-1}, {1,-1}, {-1,1}, {1,-1}, {1,1}, {-1,1} };\n"
"  VOut o; o.pos = float4(p[vid], 0, 1); o.uv = p[vid]*0.5 + 0.5; return o;\n"
"}\n"
"fragment float4 fs_write(VOut in [[stage_in]], constant float &val [[buffer(0)]]) {\n"
"  float x = val;\n"
"  for (int i = 0; i < 128; i++) x = fma(x, 0.9999f, 0.0001f * val);\n"
"  return float4(x, x, x, 1.0f);\n"
"}\n"
"fragment float4 fs_read(VOut in [[stage_in]], texture2d<float> t [[texture(0)]]) {\n"
"  constexpr sampler s(filter::nearest);\n"
"  return t.sample(s, in.uv);\n"
"}\n"
"kernel void cs_write(texture2d<float, access::write> dst [[texture(0)]],\n"
"                     constant float &val [[buffer(0)]],\n"
"                     uint2 gid [[thread_position_in_grid]]) {\n"
"  if (gid.x >= dst.get_width() || gid.y >= dst.get_height()) return;\n"
"  float x = val;\n"
"  for (int i = 0; i < 96; i++) x = fma(x, 0.9999f, 0.0001f * val);\n"
"  dst.write(float4(x, x, x, 1.0f), gid);\n"
"}\n";

typedef struct {
    int mode;
    uint32_t sid;
    int width;
    int height;
    int frames;
    uint32_t fourcc;
} ModeHeader;

typedef struct {
    int torn;
    int full_stale;
    int partial;
} ModeResult;

static MTLPixelFormat pixel_format_for_fourcc(uint32_t fourcc) {
    if (fourcc == 0x42475241u) return MTLPixelFormatBGRA8Unorm;
    if (fourcc == 0x52474241u) return MTLPixelFormatRGBA8Unorm;
    return MTLPixelFormatRGBA16Float; // 'RGhA'
}

static int run_reader(int rfd, int wfd) {
    @autoreleasepool {
        const int OW = 360, OH = 200;
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) { fprintf(stderr, "reader: no Metal device\n"); return 2; }
        NSError *err = nil;
        id<MTLLibrary> lib = [dev newLibraryWithSource:kSrc options:nil error:&err];
        if (!lib) { fprintf(stderr, "reader: shader err: %s\n", err.localizedDescription.UTF8String); return 2; }
        MTLRenderPipelineDescriptor *rpd = [MTLRenderPipelineDescriptor new];
        rpd.vertexFunction = [lib newFunctionWithName:@"vs"];
        rpd.fragmentFunction = [lib newFunctionWithName:@"fs_read"];
        rpd.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
        id<MTLRenderPipelineState> rpso = [dev newRenderPipelineStateWithDescriptor:rpd error:&err];
        id<MTLCommandQueue> q = [dev newCommandQueue];
        SEL setPri = sel_registerName("setGPUPriority:");
        if ([q respondsToSelector:setPri]) {
            ((BOOL (*)(id, SEL, NSUInteger))objc_msgSend)(q, setPri, 1);
        }
        MTLTextureDescriptor *tdOut = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:OW height:OH mipmapped:NO];
        tdOut.usage = MTLTextureUsageRenderTarget;
        tdOut.storageMode = MTLStorageModeManaged;
        id<MTLTexture> texOut = [dev newTextureWithDescriptor:tdOut];
        uint8_t *buf = (uint8_t *)malloc((size_t)OW * (size_t)OH * 4);

        ModeHeader hdr;
        while (read(rfd, &hdr, sizeof(hdr)) == (ssize_t)sizeof(hdr)) {
            IOSurfaceRef ios = IOSurfaceLookup(hdr.sid);
            if (!ios) { fprintf(stderr, "reader: IOSurfaceLookup(0x%x) failed\n", hdr.sid); free(buf); return 3; }
            MTLTextureDescriptor *tdR = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:pixel_format_for_fourcc(hdr.fourcc)
                                                                                           width:(NSUInteger)hdr.width
                                                                                          height:(NSUInteger)hdr.height
                                                                                       mipmapped:NO];
            tdR.usage = MTLTextureUsageShaderRead;
            tdR.storageMode = MTLStorageModeManaged;
            id<MTLTexture> texR = [dev newTextureWithDescriptor:tdR iosurface:ios plane:0];
            uint8_t ok = 1;
            write(wfd, &ok, 1);

            ModeResult res = {0, 0, 0};
            for (int f = 0; f < hdr.frames; f++) {
                int expect = 0;
                if (read(rfd, &expect, sizeof(expect)) != (ssize_t)sizeof(expect)) break;
                id<MTLCommandBuffer> cb = [q commandBuffer];
                MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                rp.colorAttachments[0].texture = texOut;
                rp.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
                [re setRenderPipelineState:rpso];
                [re setFragmentTexture:texR atIndex:0];
                [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6];
                [re endEncoding];
                id<MTLBlitCommandEncoder> be = [cb blitCommandEncoder];
                [be synchronizeResource:texOut];
                [be endEncoding];
                [cb commit];
                [cb waitUntilCompleted];
                [texOut getBytes:buf bytesPerRow:(NSUInteger)OW * 4 fromRegion:MTLRegionMake2D(0, 0, OW, OH) mipmapLevel:0];
                int wrong = 0;
                for (int i = 0; i < OW * OH; i++) {
                    if (abs((int)buf[i * 4 + 1] - expect) > 18) wrong++;
                }
                if (wrong > 0) {
                    res.torn++;
                    if (wrong == OW * OH) res.full_stale++;
                    else res.partial++;
                }
                write(wfd, &ok, 1);
            }
            write(wfd, &res, sizeof(res));
            CFRelease(ios);
        }
        free(buf);
        return 0;
    }
}

static IOSurfaceRef create_surface(int w, int h, uint32_t fourcc, int bpe) {
    NSDictionary *props = @{
        (__bridge NSString *)kIOSurfaceWidth: @(w),
        (__bridge NSString *)kIOSurfaceHeight: @(h),
        (__bridge NSString *)kIOSurfaceBytesPerElement: @(bpe),
        (__bridge NSString *)kIOSurfacePixelFormat: @(fourcc),
        (__bridge NSString *)kIOSurfaceIsGlobal: @YES,
    };
    return IOSurfaceCreate((__bridge CFDictionaryRef)props);
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc > 1 && strcmp(argv[1], "--reader") == 0) {
            return run_reader(atoi(argv[2]), atoi(argv[3]));
        }

        if (argc > 1 && strcmp(argv[1], "--check-compositor") == 0) {
            id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
            id<MTLCommandQueue> q = [dev newCommandQueue];
            (void)q;
            GetCalayerStatsFn getStats = resolve_calayer_stats_fn();
            uint64_t w = 0, t = 0, s = 0; int inst = -1;
            if (getStats) getStats(&w, &t, &s, &inst);
            printf("COMPOSITOR_CHECK: has_sym=%d installed=%d waits=%llu skips=%llu timeouts=%llu\n",
                   getStats != NULL ? 1 : 0, inst, (unsigned long long)w, (unsigned long long)s, (unsigned long long)t);
            if (!getStats || inst != 0 || w != 0) return 10;
            return 0;
        }

        bool expect_unprotected = (argc > 1 && strcmp(argv[1], "--expect-unprotected") == 0);

        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) { fprintf(stderr, "writer: no Metal device\n"); return 2; }
        GetCalayerStatsFn getStats = resolve_calayer_stats_fn();
        NSError *err = nil;
        id<MTLLibrary> lib = [dev newLibraryWithSource:kSrc options:nil error:&err];
        if (!lib) { fprintf(stderr, "writer: shader err: %s\n", err.localizedDescription.UTF8String); return 2; }

        MTLRenderPipelineDescriptor *rpdBGRA = [MTLRenderPipelineDescriptor new];
        rpdBGRA.vertexFunction = [lib newFunctionWithName:@"vs"];
        rpdBGRA.fragmentFunction = [lib newFunctionWithName:@"fs_write"];
        rpdBGRA.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
        id<MTLRenderPipelineState> psoBGRA = [dev newRenderPipelineStateWithDescriptor:rpdBGRA error:&err];

        MTLRenderPipelineDescriptor *rpdBGRA_sRGB = [MTLRenderPipelineDescriptor new];
        rpdBGRA_sRGB.vertexFunction = [lib newFunctionWithName:@"vs"];
        rpdBGRA_sRGB.fragmentFunction = [lib newFunctionWithName:@"fs_write"];
        rpdBGRA_sRGB.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm_sRGB;
        id<MTLRenderPipelineState> psoBGRA_sRGB = [dev newRenderPipelineStateWithDescriptor:rpdBGRA_sRGB error:&err];

        MTLRenderPipelineDescriptor *rpdF16 = [MTLRenderPipelineDescriptor new];
        rpdF16.vertexFunction = [lib newFunctionWithName:@"vs"];
        rpdF16.fragmentFunction = [lib newFunctionWithName:@"fs_write"];
        rpdF16.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA16Float;
        id<MTLRenderPipelineState> psoF16 = [dev newRenderPipelineStateWithDescriptor:rpdF16 error:&err];

        id<MTLComputePipelineState> cpso = [dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"cs_write"] error:&err];

        id<MTLCommandQueue> q = [dev newCommandQueue];
        SEL setPri = sel_registerName("setGPUPriority:");
        if ([q respondsToSelector:setPri]) {
            ((BOOL (*)(id, SEL, NSUInteger))objc_msgSend)(q, setPri, 4); // Low (Tier 3)
        }
        id<MTLSharedEvent> sigEv = [dev newSharedEvent];
        uint64_t sigVal = 0;

        // Busy scratch target to pre-load GPU queue (simulating busy RCS)
        MTLTextureDescriptor *tdBusy = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:2880 height:1500 mipmapped:NO];
        tdBusy.usage = MTLTextureUsageRenderTarget;
        tdBusy.storageMode = MTLStorageModePrivate;
        id<MTLTexture> texBusy = [dev newTextureWithDescriptor:tdBusy];

        int p2c[2], c2p[2];
        if (pipe(p2c) != 0 || pipe(c2p) != 0) return 3;
        pid_t pid = fork();
        if (pid == 0) {
            close(p2c[1]); close(c2p[0]);
            char s1[16], s2[16];
            snprintf(s1, sizeof(s1), "%d", p2c[0]);
            snprintf(s2, sizeof(s2), "%d", c2p[1]);
            execl(argv[0], argv[0], "--reader", s1, s2, NULL);
            _exit(127);
        }
        close(p2c[0]); close(c2p[1]);

        int total_torn = 0;
        CALayer *layer = [CALayer layer];

        // --- Mode 0: 'BGRA' 2880x1500 sRGB TextureView RenderPass + encodeSignalEvent + CATransaction ---
        {
            const int W = 2880, H = 1500, F = 40;
            IOSurfaceRef ios = create_surface(W, H, 0x42475241u, 4);
            MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:W height:H mipmapped:NO];
            td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead | MTLTextureUsagePixelFormatView;
            td.storageMode = MTLStorageModeManaged;
            id<MTLTexture> texBase = [dev newTextureWithDescriptor:td iosurface:ios plane:0];
            id<MTLTexture> texView = [texBase newTextureViewWithPixelFormat:MTLPixelFormatBGRA8Unorm_sRGB];

            ModeHeader hdr = {0, IOSurfaceGetID(ios), W, H, F, 0x42475241u};
            write(p2c[1], &hdr, sizeof(hdr));
            uint8_t ack = 0; read(c2p[0], &ack, 1);

            uint64_t t_tx_sum = 0;
            for (int f = 0; f < F; f++) {
                // Linear 0.78 -> sRGB ~0.90 (229); linear 0.01 -> sRGB ~0.10 (26)
                float lin = (f & 1) ? 0.78f : 0.01f;
                int expect = (f & 1) ? 229 : 26;

                id<MTLCommandBuffer> cbBusy = [q commandBuffer];
                MTLRenderPassDescriptor *rpb = [MTLRenderPassDescriptor renderPassDescriptor];
                rpb.colorAttachments[0].texture = texBusy;
                rpb.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                rpb.colorAttachments[0].storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> reb = [cbBusy renderCommandEncoderWithDescriptor:rpb];
                [reb setRenderPipelineState:psoBGRA];
                [reb setFragmentBytes:&lin length:sizeof(lin) atIndex:0];
                [reb drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6];
                [reb endEncoding];
                [cbBusy commit];

                id<MTLCommandBuffer> cb = [q commandBuffer];
                MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                rp.colorAttachments[0].texture = texView;
                rp.colorAttachments[0].loadAction = MTLLoadActionClear;
                rp.colorAttachments[0].clearColor = MTLClearColorMake(1.0 - lin, 1.0 - lin, 1.0 - lin, 1.0);
                rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
                [re setRenderPipelineState:psoBGRA_sRGB];
                [re setFragmentBytes:&lin length:sizeof(lin) atIndex:0];
                [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6];
                [re endEncoding];
                // Exact Dawn/Codex pattern: encodeSignalEvent must NOT trigger hazard skip!
                [cb encodeSignalEvent:sigEv value:++sigVal];
                [cb commit];

                uint64_t t0 = now_ns();
                [CATransaction begin];
                [layer setContents:(__bridge id)ios];
                [CATransaction commit];
                t_tx_sum += (now_ns() - t0);

                write(p2c[1], &expect, sizeof(expect));
                read(c2p[0], &ack, 1);
                [cb waitUntilCompleted];
            }
            ModeResult res = {0, 0, 0};
            read(c2p[0], &res, sizeof(res));
            total_torn += res.torn;
            printf("Mode 0 (BGRA sRGB-View Render+SignalEv+CATx): torn=%2d/%d (full_stale=%2d partial=%2d) avg_tx=%.2fms\n",
                   res.torn, F, res.full_stale, res.partial, (double)t_tx_sum / (double)F / 1e6);
            [layer setContents:nil];
            CFRelease(ios);
        }

        // --- Mode 1: 'RGBA' 1920x1080 Compute ShaderWrite + CATransaction ---
        {
            const int W = 1920, H = 1080, F = 20;
            IOSurfaceRef ios = create_surface(W, H, 0x52474241u, 4);
            MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:W height:H mipmapped:NO];
            td.usage = MTLTextureUsageShaderWrite | MTLTextureUsageShaderRead;
            td.storageMode = MTLStorageModeManaged;
            id<MTLTexture> tex = [dev newTextureWithDescriptor:td iosurface:ios plane:0];

            ModeHeader hdr = {1, IOSurfaceGetID(ios), W, H, F, 0x52474241u};
            write(p2c[1], &hdr, sizeof(hdr));
            uint8_t ack = 0; read(c2p[0], &ack, 1);

            for (int f = 0; f < F; f++) {
                float val = (f & 1) ? 0.9f : 0.1f;
                int expect = (int)(val * 255.0f);

                id<MTLCommandBuffer> cbBusy = [q commandBuffer];
                MTLRenderPassDescriptor *rpb = [MTLRenderPassDescriptor renderPassDescriptor];
                rpb.colorAttachments[0].texture = texBusy;
                rpb.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                rpb.colorAttachments[0].storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> reb = [cbBusy renderCommandEncoderWithDescriptor:rpb];
                [reb setRenderPipelineState:psoBGRA];
                [reb setFragmentBytes:&val length:sizeof(val) atIndex:0];
                [reb drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6];
                [reb endEncoding];
                [cbBusy commit];

                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLComputeCommandEncoder> ce = [cb computeCommandEncoder];
                [ce setComputePipelineState:cpso];
                [ce setTexture:tex atIndex:0];
                [ce setBytes:&val length:sizeof(val) atIndex:0];
                [ce dispatchThreads:MTLSizeMake(W, H, 1) threadsPerThreadgroup:MTLSizeMake(16, 16, 1)];
                [ce endEncoding];
                [cb commit];

                [CATransaction begin];
                [layer setContents:(__bridge id)ios];
                [CATransaction commit];

                write(p2c[1], &expect, sizeof(expect));
                read(c2p[0], &ack, 1);
                [cb waitUntilCompleted];
            }
            ModeResult res = {0, 0, 0};
            read(c2p[0], &res, sizeof(res));
            total_torn += res.torn;
            printf("Mode 1 (RGBA ComputeWrite + CATx):            torn=%2d/%d (full_stale=%2d partial=%2d)\n",
                   res.torn, F, res.full_stale, res.partial);
            [layer setContents:nil];
            CFRelease(ios);
        }

        // --- Mode 2: 'RGhA' 1920x1080 Blit copyFromTexture + setContentsChanged + CATransaction ---
        {
            const int W = 1920, H = 1080, F = 20;
            IOSurfaceRef ios = create_surface(W, H, 0x52476841u, 8);
            MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA16Float width:W height:H mipmapped:NO];
            td.usage = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;
            td.storageMode = MTLStorageModeManaged;
            id<MTLTexture> texDst = [dev newTextureWithDescriptor:td iosurface:ios plane:0];

            MTLTextureDescriptor *tdSrc = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA16Float width:W height:H mipmapped:NO];
            tdSrc.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
            tdSrc.storageMode = MTLStorageModePrivate;
            id<MTLTexture> texSrc = [dev newTextureWithDescriptor:tdSrc];

            // Pre-bind IOSurface once, then use setContentsChanged on each frame
            [layer setContents:(__bridge id)ios];

            ModeHeader hdr = {2, IOSurfaceGetID(ios), W, H, F, 0x52476841u};
            write(p2c[1], &hdr, sizeof(hdr));
            uint8_t ack = 0; read(c2p[0], &ack, 1);

            for (int f = 0; f < F; f++) {
                float val = (f & 1) ? 0.9f : 0.1f;
                int expect = (int)(val * 255.0f);

                id<MTLCommandBuffer> cbBusy = [q commandBuffer];
                MTLRenderPassDescriptor *rpb = [MTLRenderPassDescriptor renderPassDescriptor];
                rpb.colorAttachments[0].texture = texBusy;
                rpb.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                rpb.colorAttachments[0].storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> reb = [cbBusy renderCommandEncoderWithDescriptor:rpb];
                [reb setRenderPipelineState:psoBGRA];
                [reb setFragmentBytes:&val length:sizeof(val) atIndex:0];
                [reb drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6];
                [reb endEncoding];
                [cbBusy commit];

                id<MTLCommandBuffer> cb = [q commandBuffer];
                MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                rp.colorAttachments[0].texture = texSrc;
                rp.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
                [re setRenderPipelineState:psoF16];
                [re setFragmentBytes:&val length:sizeof(val) atIndex:0];
                [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6];
                [re endEncoding];
                id<MTLBlitCommandEncoder> be = [cb blitCommandEncoder];
                [be copyFromTexture:texSrc sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0)
                         sourceSize:MTLSizeMake(W,H,1) toTexture:texDst destinationSlice:0 destinationLevel:0
                  destinationOrigin:MTLOriginMake(0,0,0)];
                [be endEncoding];
                [cb commit];

                [CATransaction begin];
                if ([layer respondsToSelector:@selector(setContentsChanged)]) {
                    [layer performSelector:@selector(setContentsChanged)];
                } else {
                    [layer setContents:(__bridge id)ios];
                }
                [CATransaction commit];

                write(p2c[1], &expect, sizeof(expect));
                read(c2p[0], &ack, 1);
                [cb waitUntilCompleted];
            }
            ModeResult res = {0, 0, 0};
            read(c2p[0], &res, sizeof(res));
            total_torn += res.torn;
            printf("Mode 2 (RGhA Blit + setContentsChanged+CATx): torn=%2d/%d (full_stale=%2d partial=%2d)\n",
                   res.torn, F, res.full_stale, res.partial);
            [layer setContents:nil];
            CFRelease(ios);
        }

        // --- Mode 3: 'BGRA' 2880x1500 implicit setContents (outside explicit CATransaction) ---
        {
            const int W = 2880, H = 1500, F = 20;
            IOSurfaceRef ios = create_surface(W, H, 0x42475241u, 4);
            MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:W height:H mipmapped:NO];
            td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
            td.storageMode = MTLStorageModeManaged;
            id<MTLTexture> tex = [dev newTextureWithDescriptor:td iosurface:ios plane:0];

            ModeHeader hdr = {3, IOSurfaceGetID(ios), W, H, F, 0x42475241u};
            write(p2c[1], &hdr, sizeof(hdr));
            uint8_t ack = 0; read(c2p[0], &ack, 1);

            for (int f = 0; f < F; f++) {
                float val = (f & 1) ? 0.9f : 0.1f;
                int expect = (int)(val * 255.0f);

                id<MTLCommandBuffer> cbBusy = [q commandBuffer];
                MTLRenderPassDescriptor *rpb = [MTLRenderPassDescriptor renderPassDescriptor];
                rpb.colorAttachments[0].texture = texBusy;
                rpb.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                rpb.colorAttachments[0].storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> reb = [cbBusy renderCommandEncoderWithDescriptor:rpb];
                [reb setRenderPipelineState:psoBGRA];
                [reb setFragmentBytes:&val length:sizeof(val) atIndex:0];
                [reb drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6];
                [reb endEncoding];
                [cbBusy commit];

                id<MTLCommandBuffer> cb = [q commandBuffer];
                MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                rp.colorAttachments[0].texture = tex;
                rp.colorAttachments[0].loadAction = MTLLoadActionClear;
                rp.colorAttachments[0].clearColor = MTLClearColorMake(1.0 - val, 1.0 - val, 1.0 - val, 1.0);
                rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
                [re setRenderPipelineState:psoBGRA];
                [re setFragmentBytes:&val length:sizeof(val) atIndex:0];
                [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6];
                [re endEncoding];
                [cb commit];

                [layer setContents:(__bridge id)ios];

                write(p2c[1], &expect, sizeof(expect));
                read(c2p[0], &ack, 1);
                [cb waitUntilCompleted];
            }
            ModeResult res = {0, 0, 0};
            read(c2p[0], &res, sizeof(res));
            total_torn += res.torn;
            printf("Mode 3 (BGRA Implicit setContents):           torn=%2d/%d (full_stale=%2d partial=%2d)\n",
                   res.torn, F, res.full_stale, res.partial);
            [layer setContents:nil];
            CFRelease(ios);
        }

        close(p2c[1]); close(c2p[0]);
        int st = 0; waitpid(pid, &st, 0);

        // --- Test 4: Real Metal encodeWaitForEvent deadlock safety ---
        uint64_t w_before = 0, to_before = 0, sk_before = 0; int inst = -1;
        if (getStats) getStats(&w_before, &to_before, &sk_before, &inst);
        double deadlock_ms = 0.0;
        {
            IOSurfaceRef ios = create_surface(256, 256, 0x42475241u, 4);
            MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:256 height:256 mipmapped:NO];
            td.usage = MTLTextureUsageRenderTarget;
            td.storageMode = MTLStorageModeManaged;
            id<MTLTexture> tex = [dev newTextureWithDescriptor:td iosurface:ios plane:0];
            id<MTLSharedEvent> blockEv = [dev newSharedEvent];
            id<MTLCommandBuffer> cb = [q commandBuffer];
            [cb encodeWaitForEvent:blockEv value:999];
            MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
            rp.colorAttachments[0].texture = tex;
            rp.colorAttachments[0].loadAction = MTLLoadActionClear;
            rp.colorAttachments[0].clearColor = MTLClearColorMake(0.5, 0.5, 0.5, 1.0);
            rp.colorAttachments[0].storeAction = MTLStoreActionStore;
            id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
            [re endEncoding];
            [cb commit];

            uint64_t t0 = now_ns();
            [CATransaction begin];
            [layer setContents:(__bridge id)ios];
            [CATransaction commit];
            deadlock_ms = (double)(now_ns() - t0) / 1e6;

            blockEv.signaledValue = 999;
            [cb waitUntilCompleted];
            [layer setContents:nil];
            CFRelease(ios);
        }

        uint64_t w_after = 0, to_after = 0, sk_after = 0;
        if (getStats) getStats(&w_after, &to_after, &sk_after, &inst);

        printf("DeadlockTest (unsignaled encodeWaitForEvent): elapsed=%.2fms skips_delta=%llu timeouts=%llu\n",
               deadlock_ms, (unsigned long long)(sk_after - sk_before), (unsigned long long)to_after);
        printf("CALAYER_STATS: sym=%d installed=%d waits=%llu skips=%llu timeouts=%llu total_torn=%d\n",
               getStats != NULL ? 1 : 0, inst, (unsigned long long)w_after,
               (unsigned long long)sk_after, (unsigned long long)to_after, total_torn);

        if (expect_unprotected) {
            if (total_torn == 0) {
                fprintf(stderr, "WARN: baseline unprotected run saw 0 torn frames (GPU scheduling variance)\n");
            }
            return 0;
        }
        if (!getStats || inst != 1) { fprintf(stderr, "FAIL: v4.8 calayer hooks not installed (inst=%d)\n", inst); return 20; }
        if (total_torn != 0) { fprintf(stderr, "FAIL: expected 0 torn frames, got %d\n", total_torn); return 21; }
        if (w_before == 0) { fprintf(stderr, "FAIL: expected calayer_waits > 0\n"); return 22; }
        if (sk_before != 0) { fprintf(stderr, "FAIL: encodeSignalEvent caused false skips (%llu)\n", (unsigned long long)sk_before); return 23; }
        if (to_after != 0) { fprintf(stderr, "FAIL: unexpected timeouts (%llu)\n", (unsigned long long)to_after); return 24; }
        if (deadlock_ms >= 50.0 || (sk_after - sk_before) < 1) {
            fprintf(stderr, "FAIL: deadlock safety check failed (elapsed=%.2fms skips_delta=%llu)\n",
                    deadlock_ms, (unsigned long long)(sk_after - sk_before));
            return 25;
        }
        printf("LIVE_XPROC_CALAYER_ALL_PASS\n");
        return 0;
    }
}
