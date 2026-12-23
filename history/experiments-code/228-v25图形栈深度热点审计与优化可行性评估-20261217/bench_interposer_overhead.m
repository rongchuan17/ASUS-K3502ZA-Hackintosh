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
    double u = ru.ru_utime.tv_sec * 1e3 + ru.ru_utime.tv_usec / 1e3;
    double s = ru.ru_stime.tv_sec * 1e3 + ru.ru_stime.tv_usec / 1e3;
    return u + s;
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) {
            fprintf(stderr, "No Metal device\n");
            return 2;
        }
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

        // Warmup
        for (int i = 0; i < 30; i++) {
            id<MTLCommandBuffer> cb = [q commandBuffer];
            id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
            [enc endEncoding];
            [cb commit];
            if (i == 29) [cb waitUntilCompleted];
        }

        // Test 1: 2000 tiny RenderPass CBs (pure CPU encode+commit + GPU drain)
        const int N1 = 2000;
        double t0 = now_ms(), c0 = proc_cpu_ms();
        id<MTLCommandBuffer> last1 = nil;
        for (int i = 0; i < N1; i++) {
            @autoreleasepool {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
                [enc endEncoding];
                [cb commit];
                last1 = cb;
            }
        }
        double t1_sub = now_ms() - t0;
        double c1_sub = proc_cpu_ms() - c0;
        [last1 waitUntilCompleted];
        double t1_all = now_ms() - t0;

        // Test 2: 1000 Blit + Render same-CB transitions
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
                [enc endEncoding];
                [cb commit];
                last2 = cb;
            }
        }
        double t2_sub = now_ms() - t2_0;
        double c2_sub = proc_cpu_ms() - c2_0;
        [last2 waitUntilCompleted];
        double t2_all = now_ms() - t2_0;

        // Test 3: 500 Texture create + replaceRegion (BGRA8 128x128)
        MTLTextureDescriptor *td3 = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:128 height:128 mipmapped:NO];
        td3.usage = MTLTextureUsageShaderRead;
        td3.storageMode = MTLStorageModeManaged;
        uint8_t *px = calloc(128 * 128, 4);
        const int N3 = 500;
        double t3_0 = now_ms(), c3_0 = proc_cpu_ms();
        for (int i = 0; i < N3; i++) {
            @autoreleasepool {
                id<MTLTexture> tx = [dev newTextureWithDescriptor:td3];
                [tx replaceRegion:MTLRegionMake2D(0, 0, 128, 128) mipmapLevel:0 withBytes:px bytesPerRow:128 * 4];
            }
        }
        double t3_all = now_ms() - t3_0;
        double c3_all = proc_cpu_ms() - c3_0;
        free(px);

        // Test 4: 800 IOSurface-backed RenderPass commits (like Safari WebKit.GPU / WindowServer tiles)
        NSDictionary *surfProps = @{
            (id)kIOSurfaceWidth: @256,
            (id)kIOSurfaceHeight: @256,
            (id)kIOSurfaceBytesPerElement: @4,
            (id)kIOSurfaceBytesPerRow: @(256 * 4),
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
                [enc endEncoding];
                [cb commit];
                last4 = cb;
            }
        }
        double t4_sub = now_ms() - t4_0;
        double c4_sub = proc_cpu_ms() - c4_0;
        [last4 waitUntilCompleted];
        double t4_all = now_ms() - t4_0;
        CFRelease(surf);

        // Test 5: 4 concurrent queues x 400 CBs (multi-queue pacing test)
        id<MTLCommandQueue> qs[4];
        for (int k = 0; k < 4; k++) qs[k] = [dev newCommandQueue];
        const int N5 = 400;
        double t5_0 = now_ms(), c5_0 = proc_cpu_ms();
        dispatch_group_t grp = dispatch_group_create();
        dispatch_queue_t dq = dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0);
        for (int k = 0; k < 4; k++) {
            id<MTLCommandQueue> qk = qs[k];
            dispatch_group_async(grp, dq, ^{
                @autoreleasepool {
                    id<MTLCommandBuffer> last = nil;
                    for (int i = 0; i < N5; i++) {
                        @autoreleasepool {
                            id<MTLCommandBuffer> cb = [qk commandBuffer];
                            id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
                            [enc endEncoding];
                            [cb commit];
                            last = cb;
                        }
                    }
                    [last waitUntilCompleted];
                }
            });
        }
        dispatch_group_wait(grp, DISPATCH_TIME_FOREVER);
        double t5_all = now_ms() - t5_0;
        double c5_all = proc_cpu_ms() - c5_0;

        printf("{\"device\":\"%s\","
               "\"t1_rp2000\":{\"sub_ms\":%.2f,\"cpu_ms\":%.2f,\"all_ms\":%.2f,\"us_per_cb\":%.2f},"
               "\"t2_blit_rp1000\":{\"sub_ms\":%.2f,\"cpu_ms\":%.2f,\"all_ms\":%.2f,\"us_per_cb\":%.2f},"
               "\"t3_tex500\":{\"all_ms\":%.2f,\"cpu_ms\":%.2f,\"us_per_tex\":%.2f},"
               "\"t4_iosurf800\":{\"sub_ms\":%.2f,\"cpu_ms\":%.2f,\"all_ms\":%.2f,\"us_per_cb\":%.2f},"
               "\"t5_mq4x400\":{\"all_ms\":%.2f,\"cpu_ms\":%.2f,\"us_per_cb\":%.2f}}\n",
               dev.name.UTF8String,
               t1_sub, c1_sub, t1_all, t1_sub * 1000.0 / N1,
               t2_sub, c2_sub, t2_all, t2_sub * 1000.0 / N2,
               t3_all, c3_all, t3_all * 1000.0 / N3,
               t4_sub, c4_sub, t4_all, t4_sub * 1000.0 / N4,
               t5_all, c5_all, t5_all * 1000.0 / (4 * N5));
    }
    return 0;
}
