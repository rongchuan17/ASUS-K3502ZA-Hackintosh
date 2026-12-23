
// Clean Stage 1 A/B benchmark (fixes t5 shared-RT write race from 228 by giving each queue its own rt[k]).
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOSurface/IOSurface.h>
#import <CoreVideo/CoreVideo.h>
#import <mach/mach_time.h>
#import <sys/resource.h>
#import <stdio.h>

static double now_ms(void) {
    static mach_timebase_info_data_t tb = {0, 0};
    if (tb.denom == 0) mach_timebase_info(&tb);
    return (double)mach_absolute_time() * (double)tb.numer / (double)tb.denom / 1e6;
}

static double proc_cpu_ms(void) {
    struct rusage ru;
    getrusage(RUSAGE_SELF, &ru);
    return (ru.ru_utime.tv_sec + ru.ru_stime.tv_sec) * 1e3 + (ru.ru_utime.tv_usec + ru.ru_stime.tv_usec) / 1e3;
}

int main(void) {
    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) { fprintf(stderr, "No Metal device\n"); return 2; }
        id<MTLCommandQueue> q = [dev newCommandQueue];
        MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:256 height:256 mipmapped:NO];
        td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
        td.storageMode = MTLStorageModePrivate;
        id<MTLTexture> rt = [dev newTextureWithDescriptor:td];

        MTLRenderPassDescriptor *rpd = [MTLRenderPassDescriptor renderPassDescriptor];
        rpd.colorAttachments[0].texture = rt;
        rpd.colorAttachments[0].loadAction = MTLLoadActionClear;
        rpd.colorAttachments[0].storeAction = MTLStoreActionStore;
        rpd.colorAttachments[0].clearColor = MTLClearColorMake(0.1, 0.2, 0.3, 1.0);

        for (int i = 0; i < 30; i++) {
            id<MTLCommandBuffer> cb = [q commandBuffer];
            id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
            [enc endEncoding]; [cb commit];
            if (i == 29) [cb waitUntilCompleted];
        }

        // T1: 2000 tiny RenderPass CBs
        const int N1 = 2000;
        double t0 = now_ms(), c0 = proc_cpu_ms();
        id<MTLCommandBuffer> last1 = nil;
        for (int i = 0; i < N1; i++) {
            @autoreleasepool {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
                [enc endEncoding]; [cb commit];
                last1 = cb;
            }
        }
        double t1_sub = now_ms() - t0, c1_sub = proc_cpu_ms() - c0;
        [last1 waitUntilCompleted];
        double t1_all = now_ms() - t0;

        // T2: 1000 Blit + Render same-CB
        id<MTLBuffer> buf = [dev newBufferWithLength:4096 options:MTLResourceStorageModeShared];
        const int N2 = 1000;
        double t2_0 = now_ms(), c2_0 = proc_cpu_ms();
        id<MTLCommandBuffer> last2 = nil;
        for (int i = 0; i < N2; i++) {
            @autoreleasepool {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLBlitCommandEncoder> b = [cb blitCommandEncoder];
                [b fillBuffer:buf range:NSMakeRange(0, 256) value:(uint8_t)(i & 0xff)];
                [b endEncoding];
                id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
                [enc endEncoding]; [cb commit];
                last2 = cb;
            }
        }
        double t2_sub = now_ms() - t2_0, c2_sub = proc_cpu_ms() - c2_0;
        [last2 waitUntilCompleted];
        double t2_all = now_ms() - t2_0;

        // T4: 800 IOSurface-backed RenderPass commits
        NSDictionary *surfProps = @{
            (id)kIOSurfaceWidth: @256, (id)kIOSurfaceHeight: @256,
            (id)kIOSurfaceBytesPerElement: @4, (id)kIOSurfaceBytesPerRow: @(256 * 4),
            (id)kIOSurfacePixelFormat: @(kCVPixelFormatType_32BGRA),
        };
        IOSurfaceRef surf = IOSurfaceCreate((__bridge CFDictionaryRef)surfProps);
        MTLTextureDescriptor *td4 = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:256 height:256 mipmapped:NO];
        td4.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
        id<MTLTexture> ioTex = [dev newTextureWithDescriptor:td4 iosurface:surf plane:0];
        MTLRenderPassDescriptor *rpd4 = [MTLRenderPassDescriptor renderPassDescriptor];
        rpd4.colorAttachments[0].texture = ioTex;
        rpd4.colorAttachments[0].loadAction = MTLLoadActionClear;
        rpd4.colorAttachments[0].storeAction = MTLStoreActionStore;
        const int N4 = 800;
        double t4_0 = now_ms(), c4_0 = proc_cpu_ms();
        id<MTLCommandBuffer> last4 = nil;
        for (int i = 0; i < N4; i++) {
            @autoreleasepool {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd4];
                [enc endEncoding]; [cb commit];
                last4 = cb;
            }
        }
        double t4_sub = now_ms() - t4_0, c4_sub = proc_cpu_ms() - c4_0;
        [last4 waitUntilCompleted];
        double t4_all = now_ms() - t4_0;
        CFRelease(surf);

        // T5: 4 independent queues x 400 CBs, each with its OWN dedicated render target (zero write-write hazard!)
        id<MTLCommandQueue> qs[4];
        id<MTLTexture> rts[4];
        MTLRenderPassDescriptor *rpds[4];
        for (int k = 0; k < 4; k++) {
            qs[k] = [dev newCommandQueue];
            rts[k] = [dev newTextureWithDescriptor:td];
            rpds[k] = [MTLRenderPassDescriptor renderPassDescriptor];
            rpds[k].colorAttachments[0].texture = rts[k];
            rpds[k].colorAttachments[0].loadAction = MTLLoadActionClear;
            rpds[k].colorAttachments[0].storeAction = MTLStoreActionStore;
            rpds[k].colorAttachments[0].clearColor = MTLClearColorMake(0.1 * k, 0.2, 0.3, 1.0);
        }
        const int N5 = 400;
        double t5_0 = now_ms(), c5_0 = proc_cpu_ms();
        dispatch_group_t grp = dispatch_group_create();
        dispatch_queue_t dq = dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0);
        for (int k = 0; k < 4; k++) {
            id<MTLCommandQueue> qk = qs[k];
            MTLRenderPassDescriptor *rpdk = rpds[k];
            dispatch_group_async(grp, dq, ^{
                @autoreleasepool {
                    id<MTLCommandBuffer> last = nil;
                    for (int i = 0; i < N5; i++) {
                        @autoreleasepool {
                            id<MTLCommandBuffer> cb = [qk commandBuffer];
                            id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpdk];
                            [enc endEncoding]; [cb commit];
                            last = cb;
                        }
                    }
                    [last waitUntilCompleted];
                }
            });
        }
        dispatch_group_wait(grp, DISPATCH_TIME_FOREVER);
        double t5_all = now_ms() - t5_0, c5_all = proc_cpu_ms() - c5_0;

        printf("{\"t1_sub\":%.2f,\"t1_cpu\":%.2f,\"t1_all\":%.2f,"
               "\"t2_sub\":%.2f,\"t2_cpu\":%.2f,\"t2_all\":%.2f,"
               "\"t4_sub\":%.2f,\"t4_cpu\":%.2f,\"t4_all\":%.2f,"
               "\"t5_all\":%.2f,\"t5_cpu\":%.2f}\n",
               t1_sub, c1_sub, t1_all,
               t2_sub, c2_sub, t2_all,
               t4_sub, c4_sub, t4_all,
               t5_all, c5_all);
    }
    return 0;
}
