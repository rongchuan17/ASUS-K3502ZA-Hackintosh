#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOSurface/IOSurface.h>
#import <CoreVideo/CoreVideo.h>
#import <objc/runtime.h>
#include <pthread/qos.h>
#include <mach/mach_time.h>
#include <stdio.h>

static double now_us(void) {
    static mach_timebase_info_data_t tb = {0, 0};
    if (tb.denom == 0) mach_timebase_info(&tb);
    return (double)mach_absolute_time() * (double)tb.numer / (double)tb.denom / 1e3;
}

int main(void) {
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    // Warm up P-core turbo (~120 ms)
    volatile uint64_t spin = 0;
    double w0 = now_us();
    while (now_us() - w0 < 120000.0) { spin += 1; }

    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) return 2;
        id<MTLCommandQueue> q = [dev newCommandQueue];
        MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:256 height:256 mipmapped:NO];
        td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
        td.storageMode = MTLStorageModePrivate;
        id<MTLTexture> rt = [dev newTextureWithDescriptor:td];

        MTLRenderPassDescriptor *rpd = [MTLRenderPassDescriptor renderPassDescriptor];
        rpd.colorAttachments[0].texture = rt;
        rpd.colorAttachments[0].loadAction = MTLLoadActionClear;
        rpd.colorAttachments[0].storeAction = MTLStoreActionStore;

        NSDictionary *surfProps = @{
            (id)kIOSurfaceWidth: @256, (id)kIOSurfaceHeight: @256,
            (id)kIOSurfaceBytesPerElement: @4, (id)kIOSurfaceBytesPerRow: @(256 * 4),
            (id)kIOSurfacePixelFormat: @(kCVPixelFormatType_32BGRA),
        };
        IOSurfaceRef surf = IOSurfaceCreate((__bridge CFDictionaryRef)surfProps);
        MTLTextureDescriptor *td4 = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:256 height:256 mipmapped:NO];
        td4.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
        id<MTLTexture> ioTex = [dev newTextureWithDescriptor:td4 iosurface:surf plane:0];
        MTLRenderPassDescriptor *rpdIO = [MTLRenderPassDescriptor renderPassDescriptor];
        rpdIO.colorAttachments[0].texture = ioTex;
        rpdIO.colorAttachments[0].loadAction = MTLLoadActionClear;
        rpdIO.colorAttachments[0].storeAction = MTLStoreActionStore;

        // Warmup Metal + hooks
        for (int i = 0; i < 300; i++) {
            @autoreleasepool {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpdIO];
                [enc setFragmentTexture:ioTex atIndex:0];
                [enc endEncoding];
                if (i < 30) [cb commit];
                if (i == 29) [cb waitUntilCompleted];
            }
        }

        const int N = 20000;
        double ta0 = now_us();
        for (int i = 0; i < N; i++) {
            @autoreleasepool {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
                [enc endEncoding];
            }
        }
        double ta = (now_us() - ta0) / N;

        double tb0 = now_us();
        for (int i = 0; i < N; i++) {
            @autoreleasepool {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpdIO];
                [enc setFragmentTexture:ioTex atIndex:0];
                [enc endEncoding];
            }
        }
        double tb = (now_us() - tb0) / N;

        const int NC = 2000;
        id<MTLCommandBuffer> last = nil;
        double tc0 = now_us();
        for (int i = 0; i < NC; i++) {
            @autoreleasepool {
                id<MTLCommandBuffer> cb = [q commandBuffer];
                id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpdIO];
                [enc setFragmentTexture:ioTex atIndex:0];
                [enc endEncoding];
                [cb commit];
                last = cb;
            }
        }
        double tc_sub = (now_us() - tc0) / NC;
        [last waitUntilCompleted];
        double tc_all = (now_us() - tc0) / NC;

        printf("{\"priv_enc_us\":%.3f,\"iosurf_enc_tex_us\":%.3f,\"iosurf_commit_sub_us\":%.3f,\"iosurf_commit_all_us\":%.3f}\n",
               ta, tb, tc_sub, tc_all);
        CFRelease(surf);
    }
    return (int)(spin & 0);
}
