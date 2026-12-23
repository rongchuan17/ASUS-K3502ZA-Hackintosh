/* Live 2-process GPU priority-inversion A/B verification for libv9hdr10sync v4.9.
 *
 * Tests all cross-process IOSurface handoff paths on real AppleIntelTGLGraphicsMTLDriver:
 *   Mode A: CGIOSurfaceContext + CGContextFlush + CreateImage + MachPort (fresh 2560x1024 'BGRA' tiles — Safari WebKit.GPU)
 *   Mode B: CGIOSurfaceContext recycled tile repaint (alternating gray/white, NO MachPort after init — WebKit RemoteImageBufferSet)
 *   Mode C: Metal RenderPass + [cb waitUntilScheduled] (ANGLE WebGL eglWaitUntilWorkScheduledANGLE / presentsWithTransaction)
 *   Mode D: Real CAMetalLayer [cb presentDrawable:] / atTime: / afterMinimumDuration: (completion-time presentation + pacing)
 *   Mode E: Direct [CAMetalDrawable present] on app thread (without presentDrawable: or waitUntilScheduled)
 *   Mode F: Real encodeWaitForEvent deadlock check on waitUntilScheduled + CALayer (<50ms, 0 timeout)
 *   Mode G (--check-compositor): WindowServer/loginwindow mode -> all v4.8/v4.9 hooks disabled (installed == 0)
 */
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <IOSurface/IOSurface.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#import <objc/message.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

typedef CGContextRef (*CGIOSurfCtxCreateFn)(IOSurfaceRef, size_t, size_t, size_t, size_t, CGColorSpaceRef, CGBitmapInfo);
typedef void (*CGIOSurfSetMaskFn)(CGContextRef, uint32_t);
typedef CGImageRef (*CGIOSurfCreateImgFn)(CGContextRef);

typedef void (*GetCalayerStatsFn)(uint64_t *waits, uint64_t *timeouts, uint64_t *skips, int *installed);
typedef void (*GetV49StatsFn)(uint64_t *cg_w, uint64_t *cg_s, uint64_t *sc_u, uint64_t *sc_s,
                              uint64_t *pr_d, uint64_t *pr_dir, int *pr_i, int *dr_i);

static uint64_t now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_UPTIME_RAW, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

static void *resolve_v9_sym(const char *name) {
    void *p = dlsym(RTLD_DEFAULT, name);
    if (!p) {
        void *h = dlopen("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib", RTLD_LAZY | RTLD_NOLOAD);
        if (h) p = dlsym(h, name);
    }
    return p;
}

static NSString *kSrc = @
"#include <metal_stdlib>\n"
"using namespace metal;\n"
"struct VOut { float4 pos [[position]]; float2 uv; };\n"
"vertex VOut vs(uint vid [[vertex_id]]) {\n"
"  float2 p[6] = { {-1,-1}, {1,-1}, {-1,1}, {-1,1}, {1,-1}, {1,1} };\n"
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
"}\n";

typedef struct {
    uint32_t sid;
    int w, h;
    int expectG;
} ReadReq;

typedef struct {
    int wrongPx;
    int blackPx;
    int totalPx;
    int meanG;
} ReadResp;

static int run_reader(int rfd, int wfd) {
    @autoreleasepool {
        const int OW = 256, OH = 128;
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) return 2;
        NSError *err = nil;
        id<MTLLibrary> lib = [dev newLibraryWithSource:kSrc options:nil error:&err];
        MTLRenderPipelineDescriptor *rpd = [MTLRenderPipelineDescriptor new];
        rpd.vertexFunction = [lib newFunctionWithName:@"vs"];
        rpd.fragmentFunction = [lib newFunctionWithName:@"fs_read"];
        rpd.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
        id<MTLRenderPipelineState> rpso = [dev newRenderPipelineStateWithDescriptor:rpd error:&err];
        id<MTLCommandQueue> q = [dev newCommandQueue];
        SEL setPri = sel_registerName("setGPUPriority:");
        if ([q respondsToSelector:setPri]) ((BOOL (*)(id, SEL, NSUInteger))objc_msgSend)(q, setPri, 1);

        MTLTextureDescriptor *tdOut = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:OW height:OH mipmapped:NO];
        tdOut.usage = MTLTextureUsageRenderTarget;
        tdOut.storageMode = MTLStorageModeManaged;
        id<MTLTexture> texOut = [dev newTextureWithDescriptor:tdOut];
        uint8_t *buf = (uint8_t *)malloc(OW * OH * 4);

        ReadReq req;
        while (read(rfd, &req, sizeof(req)) == (ssize_t)sizeof(req)) {
            IOSurfaceRef ios = IOSurfaceLookup(req.sid);
            ReadResp resp = {OW * OH, OW * OH, OW * OH, -1};
            if (ios) {
                MTLTextureDescriptor *tdR = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                               width:(NSUInteger)req.w
                                                                                              height:(NSUInteger)req.h
                                                                                           mipmapped:NO];
                tdR.usage = MTLTextureUsageShaderRead;
                tdR.storageMode = MTLStorageModeManaged;
                id<MTLTexture> texR = [dev newTextureWithDescriptor:tdR iosurface:ios plane:0];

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
                [texOut getBytes:buf bytesPerRow:OW * 4 fromRegion:MTLRegionMake2D(0, 0, OW, OH) mipmapLevel:0];

                long sumG = 0;
                int blk = 0, wrong = 0;
                for (int i = 0; i < OW * OH; i++) {
                    int g = buf[i * 4 + 1];
                    sumG += g;
                    if (g < 8) blk++;
                    if (abs(g - req.expectG) > 22) wrong++;
                }
                resp.wrongPx = wrong;
                resp.blackPx = blk;
                resp.meanG = (int)(sumG / (OW * OH));
                CFRelease(ios);
            }
            write(wfd, &resp, sizeof(resp));
        }
        free(buf);
        return 0;
    }
}

static IOSurfaceRef make_surf(int w, int h, uint32_t fourcc) {
    NSDictionary *props = @{
        (id)kIOSurfaceWidth: @(w),
        (id)kIOSurfaceHeight: @(h),
        (id)kIOSurfaceBytesPerElement: @4,
        (id)kIOSurfacePixelFormat: @(fourcc),
        (id)kIOSurfaceIsGlobal: @YES,
    };
    return IOSurfaceCreate((__bridge CFDictionaryRef)props);
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc > 1 && strcmp(argv[1], "--reader") == 0) {
            return run_reader(atoi(argv[2]), atoi(argv[3]));
        }

        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) { fprintf(stderr, "no Metal device\n"); return 2; }
        id<MTLCommandQueue> initQ = [dev newCommandQueue];
        (void)initQ;

        GetCalayerStatsFn getCA = (GetCalayerStatsFn)resolve_v9_sym("v9hdr10sync_get_calayer_stats");
        GetV49StatsFn getV49 = (GetV49StatsFn)resolve_v9_sym("v9hdr10sync_get_v49_stats");

        if (argc > 1 && strcmp(argv[1], "--check-compositor") == 0) {
            uint64_t cw=0, ct=0, cs=0; int ci=-1;
            uint64_t cgw=0, cgs=0, su=0, ss=0, pd=0, pdir=0; int pi=-1, di=-1;
            if (getCA) getCA(&cw, &ct, &cs, &ci);
            if (getV49) getV49(&cgw, &cgs, &su, &ss, &pd, &pdir, &pi, &di);
            printf("COMPOSITOR_CHECK: has_v49=%d calayer_inst=%d present_inst=%d drawable_inst=%d cg_w=%llu sched_u=%llu pres_d=%llu\n",
                   getV49 != NULL ? 1 : 0, ci, pi, di,
                   (unsigned long long)cgw, (unsigned long long)su, (unsigned long long)pd);
            if (!getV49 || ci != 0 || pi != 0 || di != 0) return 10;
            return 0;
        }

        bool expect_clean = (argc > 1 && strcmp(argv[1], "--expect-clean") == 0);
        printf("Device: %s | has_v49_sym=%d\n", dev.name.UTF8String, getV49 != NULL ? 1 : 0);

        void *cg = dlopen("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics", RTLD_LAZY);
        CGIOSurfCtxCreateFn pCreate = (CGIOSurfCtxCreateFn)dlsym(cg, "CGIOSurfaceContextCreate");
        CGIOSurfSetMaskFn pSetMask = (CGIOSurfSetMaskFn)dlsym(cg, "CGIOSurfaceContextSetDisplayMask");
        CGIOSurfCreateImgFn pCreateImg = (CGIOSurfCreateImgFn)dlsym(cg, "CGIOSurfaceContextCreateImage");

        NSError *err = nil;
        id<MTLLibrary> lib = [dev newLibraryWithSource:kSrc options:nil error:&err];
        MTLRenderPipelineDescriptor *rpd = [MTLRenderPipelineDescriptor new];
        rpd.vertexFunction = [lib newFunctionWithName:@"vs"];
        rpd.fragmentFunction = [lib newFunctionWithName:@"fs_write"];
        rpd.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
        id<MTLRenderPipelineState> psoW = [dev newRenderPipelineStateWithDescriptor:rpd error:&err];

        id<MTLCommandQueue> qLow = [dev newCommandQueue];
        SEL setPri = sel_registerName("setGPUPriority:");
        if ([qLow respondsToSelector:setPri]) ((BOOL (*)(id, SEL, NSUInteger))objc_msgSend)(qLow, setPri, 4);

        MTLTextureDescriptor *tdBusy = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:2560 height:1024 mipmapped:NO];
        tdBusy.usage = MTLTextureUsageRenderTarget;
        tdBusy.storageMode = MTLStorageModePrivate;
        id<MTLTexture> texBusy = [dev newTextureWithDescriptor:tdBusy];

        int p2c[2], c2p[2];
        pipe(p2c); pipe(c2p);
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

        auto preloadBusy = [&]() {
            float v = 0.5f;
            for (int b = 0; b < 3; b++) {
                id<MTLCommandBuffer> cb = [qLow commandBuffer];
                MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                rp.colorAttachments[0].texture = texBusy;
                rp.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
                [re setRenderPipelineState:psoW];
                [re setFragmentBytes:&v length:sizeof(v) atIndex:0];
                [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6];
                [re endEncoding];
                [cb commit];
            }
        };

        CGColorSpaceRef cs = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        CGBitmapInfo bi = (CGBitmapInfo)kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Little;
        uint32_t dmask = CGDisplayIDToOpenGLDisplayMask(CGMainDisplayID());

        // --- Mode A: CGIOSurfaceContext fresh tiles (exact Safari WebKit.GPU path) ---
        int mA_bad = 0, mA_black = 0;
        uint64_t mA_flush_ns = 0;
        for (int f = 0; f < 30; f++) {
            IOSurfaceRef surf = make_surf(2560, 1024, 0x42475241u);
            CGContextRef ctx = pCreate(surf, 2560, 1024, 8, 32, cs, bi);
            if (pSetMask) pSetMask(ctx, dmask);
            preloadBusy();
            CGContextSetRGBFillColor(ctx, 1.0, 1.0, 1.0, 1.0);
            CGContextFillRect(ctx, CGRectMake(0, 0, 2560, 1024));
            uint64_t t0 = now_ns();
            CGContextFlush(ctx);
            if (pCreateImg) { CGImageRef im = pCreateImg(ctx); if (im) CFRelease(im); }
            mA_flush_ns += (now_ns() - t0);

            mach_port_t mp = IOSurfaceCreateMachPort(surf);
            ReadReq req = { (uint32_t)IOSurfaceGetID(surf), 2560, 1024, 255 };
            write(p2c[1], &req, sizeof(req));
            ReadResp resp; read(c2p[0], &resp, sizeof(resp));
            if (mp) mach_port_deallocate(mach_task_self(), mp);
            if (resp.blackPx == resp.totalPx) mA_black++;
            if (resp.wrongPx > 0) mA_bad++;
            CGContextRelease(ctx);
            CFRelease(surf);
        }
        printf("Mode A (CGIOSurfaceContext fresh 2560x1024 'BGRA'): bad=%d/30 full_black=%d/30 avg_flush=%.2fms\n",
               mA_bad, mA_black, (double)mA_flush_ns / 30.0 / 1e6);

        // --- Mode B: CGIOSurfaceContext recycled tile repaint (NO MachPort after init) ---
        int mB_bad = 0;
        IOSurfaceRef recSurf = make_surf(2560, 1024, 0x42475241u);
        CGContextRef recCtx = pCreate(recSurf, 2560, 1024, 8, 32, cs, bi);
        if (pSetMask) pSetMask(recCtx, dmask);
        for (int f = 0; f < 30; f++) {
            double col = (f & 1) ? 1.0 : 0.3;
            int expectG = (f & 1) ? 255 : 76;
            preloadBusy();
            CGContextSetRGBFillColor(recCtx, col, col, col, 1.0);
            CGContextFillRect(recCtx, CGRectMake(0, 0, 2560, 1024));
            CGContextFlush(recCtx);
            ReadReq req = { (uint32_t)IOSurfaceGetID(recSurf), 2560, 1024, expectG };
            write(p2c[1], &req, sizeof(req));
            ReadResp resp; read(c2p[0], &resp, sizeof(resp));
            if (resp.wrongPx > 0) mB_bad++;
        }
        CGContextRelease(recCtx);
        CFRelease(recSurf);
        printf("Mode B (CGIOSurfaceContext recycled alternating): bad=%d/30\n", mB_bad);

        // --- Mode C: Metal RenderPass + waitUntilScheduled (ANGLE / presentsWithTransaction) ---
        int mC_bad = 0, mC_black = 0;
        for (int f = 0; f < 30; f++) {
            IOSurfaceRef surf = make_surf(2560, 1024, 0x42475241u);
            MTLTextureDescriptor *tdW = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:2560 height:1024 mipmapped:NO];
            tdW.usage = MTLTextureUsageRenderTarget;
            tdW.storageMode = MTLStorageModeManaged;
            id<MTLTexture> texW = [dev newTextureWithDescriptor:tdW iosurface:surf plane:0];
            preloadBusy();
            float white = 1.0f;
            id<MTLCommandBuffer> cb = [qLow commandBuffer];
            MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
            rp.colorAttachments[0].texture = texW;
            rp.colorAttachments[0].loadAction = MTLLoadActionDontCare;
            rp.colorAttachments[0].storeAction = MTLStoreActionStore;
            id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
            [re setRenderPipelineState:psoW];
            [re setFragmentBytes:&white length:sizeof(white) atIndex:0];
            [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6];
            [re endEncoding];
            [cb commit];
            [cb waitUntilScheduled];

            ReadReq req = { (uint32_t)IOSurfaceGetID(surf), 2560, 1024, 255 };
            write(p2c[1], &req, sizeof(req));
            ReadResp resp; read(c2p[0], &resp, sizeof(resp));
            [cb waitUntilCompleted];
            if (resp.blackPx == resp.totalPx) mC_black++;
            if (resp.wrongPx > 0) mC_bad++;
            CFRelease(surf);
        }
        printf("Mode C (Metal waitUntilScheduled handoff): bad=%d/30 full_black=%d/30\n", mC_bad, mC_black);

        // --- Mode D: Real CAMetalLayer presentDrawable* (deferred to completion + timing) ---
        CAMetalLayer *ml = [CAMetalLayer layer];
        ml.device = dev;
        ml.pixelFormat = MTLPixelFormatBGRA8Unorm;
        ml.drawableSize = CGSizeMake(1280, 720);
        ml.framebufferOnly = NO;
        int mD_premature = 0, mD_presented = 0;
        uint64_t mD_t0 = now_ns();
        for (int f = 0; f < 18; f++) {
            @autoreleasepool {
                id<CAMetalDrawable> dr = [ml nextDrawable];
                if (!dr) continue;
                preloadBusy();
                float white = 1.0f;
                id<MTLCommandBuffer> cb = [qLow commandBuffer];
                __block int gpuDone = 0;
                [cb addCompletedHandler:^(id<MTLCommandBuffer> done) { (void)done; __atomic_store_n(&gpuDone, 1, __ATOMIC_RELEASE); }];
                MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                rp.colorAttachments[0].texture = dr.texture;
                rp.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
                [re setRenderPipelineState:psoW];
                [re setFragmentBytes:&white length:sizeof(white) atIndex:0];
                [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6];
                [re endEncoding];
                __block int presentCalled = 0;
                __block int presentBeforeGpuDone = 0;
                SEL addSchedP = sel_registerName("addPresentScheduledHandler:");
                if ([dr respondsToSelector:addSchedP]) {
                    void (^ph)(id<MTLDrawable>) = ^(id<MTLDrawable> d) {
                        (void)d;
                        if (__atomic_load_n(&gpuDone, __ATOMIC_ACQUIRE) == 0) __atomic_store_n(&presentBeforeGpuDone, 1, __ATOMIC_RELEASE);
                        __atomic_store_n(&presentCalled, 1, __ATOMIC_RELEASE);
                    };
                    ((void (*)(id, SEL, id))objc_msgSend)(dr, addSchedP, ph);
                }
                if ((f % 3) == 0) [cb presentDrawable:dr];
                else if ((f % 3) == 1) [cb presentDrawable:dr atTime:CACurrentMediaTime() + 0.008];
                else [cb presentDrawable:dr afterMinimumDuration:0.004];
                [cb commit];
                [cb waitUntilCompleted];
                usleep(2000);
                if (__atomic_load_n(&presentCalled, __ATOMIC_ACQUIRE)) mD_presented++;
                if (__atomic_load_n(&presentBeforeGpuDone, __ATOMIC_ACQUIRE)) mD_premature++;
            }
        }
        double mD_ms = (double)(now_ns() - mD_t0) / 1e6;
        printf("Mode D (Real CAMetalLayer presentDrawable* 18f): premature=%d/18 presentScheduled_fired=%d/18 total=%.1fms\n",
               mD_premature, mD_presented, mD_ms);

        // --- Mode E: Direct [CAMetalDrawable present] on app thread (NO presentDrawable:, NO waitUntilScheduled) ---
        int mE_premature = 0;
        for (int f = 0; f < 15; f++) {
            @autoreleasepool {
                id<CAMetalDrawable> dr = [ml nextDrawable];
                if (!dr) continue;
                preloadBusy();
                float white = (f & 1) ? 1.0f : 0.25f;
                id<MTLCommandBuffer> cb = [qLow commandBuffer];
                MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                rp.colorAttachments[0].texture = dr.texture;
                rp.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
                [re setRenderPipelineState:psoW];
                [re setFragmentBytes:&white length:sizeof(white) atIndex:0];
                [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6];
                [re endEncoding];
                [cb commit];
                [dr present]; // direct present on app thread!
                // On v4.9, [dr present] must have waited until cb completed (status == 4)!
                if (cb.status != MTLCommandBufferStatusCompleted) mE_premature++;
                [cb waitUntilCompleted];
            }
        }
        printf("Mode E (Direct CAMetalDrawable -present): premature=%d/15\n", mE_premature);

        // --- Mode F: Real encodeWaitForEvent deadlock check (CA queue commit + CALayer + peer waitUntilScheduled) ---
        id<MTLSharedEvent> ev = [dev newSharedEvent];
        IOSurfaceRef dsurf = make_surf(512, 512, 0x42475241u);
        MTLTextureDescriptor *tdD = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:512 height:512 mipmapped:NO];
        tdD.usage = MTLTextureUsageRenderTarget;
        tdD.storageMode = MTLStorageModeManaged;
        id<MTLTexture> texD = [dev newTextureWithDescriptor:tdD iosurface:dsurf plane:0];

        // F1: com.apple.coreanimation.CGIOSurfaceContext queue + encodeWaitForEvent -> commit MUST NOT block!
        id<MTLCommandQueue> qCA = [dev newCommandQueue];
        qCA.label = @"com.apple.coreanimation.CGIOSurfaceContext";
        id<MTLCommandBuffer> cbDeadCA = [qCA commandBuffer];
        [cbDeadCA encodeWaitForEvent:ev value:1];
        MTLRenderPassDescriptor *rpD = [MTLRenderPassDescriptor renderPassDescriptor];
        rpD.colorAttachments[0].texture = texD;
        rpD.colorAttachments[0].loadAction = MTLLoadActionClear;
        rpD.colorAttachments[0].storeAction = MTLStoreActionStore;
        id<MTLRenderCommandEncoder> reD = [cbDeadCA renderCommandEncoderWithDescriptor:rpD];
        [reD endEncoding];
        uint64_t dt0 = now_ns();
        [cbDeadCA commit];
        // F2: CALayer.setContents while cbDeadCA is waiting on unsignaled event -> MUST skip immediately!
        CALayer *dl = [CALayer layer];
        dl.contents = (__bridge id)dsurf;
        double dead_ms = (double)(now_ns() - dt0) / 1e6;
        // F3: waitUntilScheduled on a CB with encodeWaitForEvent (signal event after 15ms from bg thread, verify sched_sk++)
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 15 * NSEC_PER_MSEC), dispatch_get_global_queue(0, 0), ^{
            ev.signaledValue = 1;
        });
        [cbDeadCA waitUntilScheduled];
        [cbDeadCA waitUntilCompleted];
        CFRelease(dsurf);
        printf("Mode F (Real encodeWaitForEvent deadlock check): commit+CALayer=%.2fms (must be <50ms)\n", dead_ms);

        // Print stats
        uint64_t cw=0, ct=0, cs_sk=0; int ci=-1;
        uint64_t cgw=0, cgs=0, su=0, ss=0, pd=0, pdir=0; int pi=-1, di=-1;
        if (getCA) getCA(&cw, &ct, &cs_sk, &ci);
        if (getV49) getV49(&cgw, &cgs, &su, &ss, &pd, &pdir, &pi, &di);
        printf("STATS: calayer(inst=%d w=%llu sk=%llu to=%llu) v49(cg_w=%llu cg_sk=%llu sched_u=%llu sched_sk=%llu pres_def=%llu pres_dir=%llu pres_inst=%d dr_inst=%d)\n",
               ci, (unsigned long long)cw, (unsigned long long)cs_sk, (unsigned long long)ct,
               (unsigned long long)cgw, (unsigned long long)cgs, (unsigned long long)su, (unsigned long long)ss,
               (unsigned long long)pd, (unsigned long long)pdir, pi, di);

        CGColorSpaceRelease(cs);
        close(p2c[1]); close(c2p[0]);
        waitpid(pid, NULL, 0);

        if (expect_clean) {
            if (mA_bad != 0 || mB_bad != 0 || mC_bad != 0 || mD_premature != 0 || mE_premature != 0 || dead_ms >= 50.0 || ct != 0 || cgs < 1 || ss < 1) {
                fprintf(stderr, "FAIL: expect_clean violated!\n");
                return 1;
            }
            printf("ALL_V49_LIVE_CHECKS_PASS\n");
        }
    }
    return 0;
}
