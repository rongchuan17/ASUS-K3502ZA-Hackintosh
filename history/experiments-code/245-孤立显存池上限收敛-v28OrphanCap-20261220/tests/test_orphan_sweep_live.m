#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <stdio.h>

int main(void) {
    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) {
            fprintf(stderr, "No Metal device\n");
            return 1;
        }
        id<MTLCommandQueue> q = [dev newCommandQueue];
        if (!q) {
            fprintf(stderr, "No command queue\n");
            return 2;
        }

        const int count = 64; // 64 * 4 MB = 256 MB of GPU-touched textures
        NSMutableArray<id<MTLTexture>> *texs = [NSMutableArray arrayWithCapacity:count];
        MTLTextureDescriptor *desc = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                        width:1024
                                                                                       height:1024
                                                                                    mipmapped:NO];
        desc.storageMode = MTLStorageModePrivate;
        desc.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;

        id<MTLCommandBuffer> cb = [q commandBuffer];
        for (int i = 0; i < count; i++) {
            id<MTLTexture> t = [dev newTextureWithDescriptor:desc];
            if (!t) {
                fprintf(stderr, "Texture alloc failed at %d\n", i);
                return 3;
            }
            MTLRenderPassDescriptor *rpd = [MTLRenderPassDescriptor renderPassDescriptor];
            rpd.colorAttachments[0].texture = t;
            rpd.colorAttachments[0].loadAction = MTLLoadActionClear;
            rpd.colorAttachments[0].storeAction = MTLStoreActionStore;
            rpd.colorAttachments[0].clearColor = MTLClearColorMake(0.1, 0.2, 0.3, 1.0);
            id<MTLRenderCommandEncoder> enc = [cb renderCommandEncoderWithDescriptor:rpd];
            [enc endEncoding];
            [texs addObject:t];
        }
        [cb commit];
        [cb waitUntilCompleted];
        if (cb.status != MTLCommandBufferStatusCompleted) {
            fprintf(stderr, "CB status=%lu\n", (unsigned long)cb.status);
            return 4;
        }
        printf("Rendered and releasing %d x 4MB (256 MB) Private MTLTextures\n", count);
        [texs removeAllObjects];
    }
    return 0;
}
