#import <Foundation/Foundation.h>
#import <IOSurface/IOSurface.h>
#import <Metal/Metal.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>

typedef void (*InitStatsFn)(uint64_t *, uint64_t *, uint64_t *);

static uint64_t now_ns(void) {
    return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
}

static id<MTLTexture> make_iosurface_tex(id<MTLDevice> dev, NSUInteger w, NSUInteger h) {
    NSDictionary *props = @{
        (id)kIOSurfaceWidth: @(w),
        (id)kIOSurfaceHeight: @(h),
        (id)kIOSurfaceBytesPerElement: @4,
        (id)kIOSurfaceBytesPerRow: @(w * 4),
        (id)kIOSurfaceAllocSize: @(w * h * 4),
        (id)kIOSurfacePixelFormat: @(0x42475241U),
    };
    IOSurfaceRef s = IOSurfaceCreate((__bridge CFDictionaryRef)props);
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                  width:w
                                                                                 height:h
                                                                              mipmapped:NO];
    td.storageMode = MTLStorageModeManaged;
    td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    id<MTLTexture> tex = [dev newTextureWithDescriptor:td iosurface:s plane:0];
    CFRelease(s);
    return tex;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        int frames = (argc > 1) ? atoi(argv[1]) : 360;
        int w = (argc > 2) ? atoi(argv[2]) : 1440;
        int h = (argc > 3) ? atoi(argv[3]) : 900;
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        id<MTLCommandQueue> q = [dev newCommandQueue];
        id<MTLSharedEvent> ev = [dev newSharedEvent];
        id<MTLTexture> tex[3];
        for (int i = 0; i < 3; i++) tex[i] = make_iosurface_tex(dev, (NSUInteger)w, (NSUInteger)h);

        InitStatsFn getStats = (InitStatsFn)dlsym(RTLD_DEFAULT, "v9mtlinitfix_get_stats");
        Dl_info di = {0};
        if (getStats) dladdr((const void *)getStats, &di);

        // Warmup 20 frames
        for (int i = 0; i < 20; i++) {
            @autoreleasepool {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                rp.colorAttachments[0].texture = tex[i % 3];
                rp.colorAttachments[0].loadAction = MTLLoadActionClear;
                rp.colorAttachments[0].clearColor = MTLClearColorMake(0.1, 0.2, 0.3, 1.0);
                rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
                [re endEncoding];
                [cb encodeSignalEvent:ev value:(uint64_t)(i + 1)];
                [cb commit];
                if (i == 19) [cb waitUntilCompleted];
            }
        }

        uint64_t d0 = 0, sw0 = 0, th0 = 0, d1 = 0, sw1 = 0, th1 = 0;
        if (getStats) getStats(&d0, &sw0, &th0);
        struct rusage ru0, ru1;
        getrusage(RUSAGE_SELF, &ru0);
        uint64_t t0 = now_ns();
        const uint64_t period_ns = 8333333ULL; // 120 Hz
        double enc_sum_us = 0.0;
        id<MTLCommandBuffer> last_cb = nil;

        for (int i = 0; i < frames; i++) {
            uint64_t target = t0 + (uint64_t)i * period_ns;
            uint64_t cur = now_ns();
            if (cur < target) {
                uint64_t d = target - cur;
                struct timespec ts = { (time_t)(d / 1000000000ULL), (long)(d % 1000000000ULL) };
                nanosleep(&ts, NULL);
            }
            @autoreleasepool {
                uint64_t e0 = now_ns();
                id<MTLCommandBuffer> cb = [q commandBuffer];
                MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                rp.colorAttachments[0].texture = tex[i % 3];
                rp.colorAttachments[0].loadAction = MTLLoadActionClear;
                rp.colorAttachments[0].clearColor = MTLClearColorMake((i & 255) / 255.0, 0.2, 0.3, 1.0);
                rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
                [re endEncoding];
                [cb encodeSignalEvent:ev value:(uint64_t)(100 + i)];
                [cb commit];
                uint64_t e1 = now_ns();
                enc_sum_us += (double)(e1 - e0) / 1000.0;
                if (i == frames - 1) last_cb = [cb retain];
            }
        }
        if (last_cb) {
            [last_cb waitUntilCompleted];
            [last_cb release];
        }
        uint64_t t1 = now_ns();
        getrusage(RUSAGE_SELF, &ru1);
        if (getStats) getStats(&d1, &sw1, &th1);
        double user_ms = ((ru1.ru_utime.tv_sec - ru0.ru_utime.tv_sec) * 1e3) + ((ru1.ru_utime.tv_usec - ru0.ru_utime.tv_usec) / 1e3);
        double sys_ms  = ((ru1.ru_stime.tv_sec - ru0.ru_stime.tv_sec) * 1e3) + ((ru1.ru_stime.tv_usec - ru0.ru_stime.tv_usec) / 1e3);
        printf("RESULT dylib=%s frames=%d wall_ms=%.1f enc_avg_us=%.2f cpu_total_ms=%.1f bcs_drains=%llu split_waits=%llu throttled=%llu\n",
               di.dli_fname ? di.dli_fname : "?",
               frames, (double)(t1 - t0) / 1e6, enc_sum_us / frames, user_ms + sys_ms,
               (unsigned long long)(d1 - d0), (unsigned long long)(sw1 - sw0), (unsigned long long)(th1 - th0));
    }
    return 0;
}
