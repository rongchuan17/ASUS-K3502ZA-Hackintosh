#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOSurface/IOSurface.h>
#include <dlfcn.h>
#include <math.h>
#include <stdio.h>
#include <stdint.h>

typedef void (*v9cf_stats_fn)(uint64_t*, uint64_t*, uint64_t*);

static uint8_t to_unorm8(double v) {
  int r = (int)llround(fmin(1.0, fmax(0.0, v)) * 255.0);
  return (uint8_t)r;
}

static uint32_t expected_bgra(MTLClearColor cc) {
  uint8_t b = to_unorm8(cc.blue), g = to_unorm8(cc.green), r = to_unorm8(cc.red), a = to_unorm8(cc.alpha);
  return ((uint32_t)a << 24) | ((uint32_t)r << 16) | ((uint32_t)g << 8) | (uint32_t)b;
}

static id<MTLTexture> make_tex(id<MTLDevice> d, MTLPixelFormat fmt, int w, int h, BOOL io, int *outPitch) {
  int pitch = ((4 * w + 255) / 256) * 256;
  if (outPitch) *outPitch = pitch;
  MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:fmt width:w height:h mipmapped:NO];
  td.storageMode = io ? MTLStorageModeManaged : MTLStorageModePrivate;
  td.usage = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;
  if (!io) return [d newTextureWithDescriptor:td];
  NSDictionary *props = @{(id)kIOSurfaceWidth:@(w),(id)kIOSurfaceHeight:@(h),(id)kIOSurfaceBytesPerElement:@4,(id)kIOSurfaceBytesPerRow:@(pitch),(id)kIOSurfaceAllocSize:@(pitch*h),(id)kIOSurfacePixelFormat:@((OSType)'BGRA')};
  IOSurfaceRef s = IOSurfaceCreate((__bridge CFDictionaryRef)props);
  id<MTLTexture> t = s ? [d newTextureWithDescriptor:td iosurface:s plane:0] : nil;
  if (s) CFRelease(s);
  return t;
}

int main(void) {
  @autoreleasepool {
    id<MTLDevice> d = MTLCreateSystemDefaultDevice();
    id<MTLCommandQueue> q = [d newCommandQueue];
    v9cf_stats_fn cfStats = (v9cf_stats_fn)dlsym(dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",RTLD_NOLOAD|RTLD_LAZY), "v9clearfix_get_stats");
    if (!d || !q || !cfStats) { fprintf(stderr, "FATAL: missing device/queue/v9clearfix_get_stats\n"); return 1; }

    NSString *msl = @"#include <metal_stdlib>\nusing namespace metal;\n"
                    @"kernel void read_u8(texture2d<float,access::read> t[[texture(0)]],device uchar4*out[[buffer(0)]],uint2 p[[thread_position_in_grid]]){"
                    @"float4 v=t.read(p);out[p.y*t.get_width()+p.x]=uchar4(round(clamp(v,0.0f,1.0f)*255.0f));}";
    NSError *err = nil;
    id<MTLLibrary> lib = [d newLibraryWithSource:msl options:nil error:&err];
    id<MTLComputePipelineState> pso = [d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"read_u8"] error:&err];
    if (!pso) { NSLog(@"%@", err); return 2; }

    int fails = 0, grid_cases = 0;
    MTLClearColor col = MTLClearColorMake(0.20, 0.40, 0.60, 0.80);
    uint32_t expBGRA = expected_bgra(col);

    // 1. 1..17 x 1..17 full grid (Private + Managed) with non-zero color & swapped compute-first readback
    for (int io = 0; io < 2; io++) {
      for (int w = 1; w <= 17; w++) {
        for (int h = 1; h <= 17; h++) @autoreleasepool {
          int pitch = 0;
          id<MTLTexture> tex = make_tex(d, MTLPixelFormatBGRA8Unorm, w, h, io, &pitch);
          id<MTLBuffer> out = [d newBufferWithLength:pitch * h options:MTLResourceStorageModeShared];
          id<MTLBuffer> compOut = [d newBufferWithLength:4 * w * h options:MTLResourceStorageModeShared];
          id<MTLCommandBuffer> cb = [q commandBuffer];
          MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
          rp.colorAttachments[0].texture = tex;
          rp.colorAttachments[0].loadAction = MTLLoadActionClear;
          rp.colorAttachments[0].storeAction = MTLStoreActionStore;
          rp.colorAttachments[0].clearColor = col;
          [[cb renderCommandEncoderWithDescriptor:rp] endEncoding];
          [cb commit]; [cb waitUntilCompleted];

          // Compute FIRST, then Blit
          cb = [q commandBuffer];
          id<MTLComputeCommandEncoder> ce = [cb computeCommandEncoder];
          [ce setComputePipelineState:pso]; [ce setTexture:tex atIndex:0]; [ce setBuffer:compOut offset:0 atIndex:0];
          [ce dispatchThreads:MTLSizeMake(w, h, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)]; [ce endEncoding];
          id<MTLBlitCommandEncoder> bl = [cb blitCommandEncoder];
          [bl copyFromTexture:tex sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(w,h,1)
                     toBuffer:out destinationOffset:0 destinationBytesPerRow:pitch destinationBytesPerImage:pitch*h];
          [bl endEncoding];
          [cb commit]; [cb waitUntilCompleted];

          int bad = 0;
          for (int y = 0; y < h; y++) {
            uint32_t *br = (uint32_t *)((uint8_t *)out.contents + y * pitch);
            uint8_t *cr = (uint8_t *)compOut.contents + y * w * 4;
            for (int x = 0; x < w; x++) {
              if (br[x] != expBGRA) bad++;
              if (cr[0] != to_unorm8(col.red) || cr[1] != to_unorm8(col.green) ||
                  cr[2] != to_unorm8(col.blue) || cr[3] != to_unorm8(col.alpha)) bad++;
              cr += 4;
            }
          }
          if (bad) { fails++; printf("GRID_FAIL io=%d %dx%d bad=%d\n", io, w, h, bad); }
          grid_cases++;
        }
      }
    }

    // 2. sRGB (BGRA8Unorm_sRGB 5x5 vs 64x64 reference)
    {
      int p5 = 0, p64 = 0;
      id<MTLTexture> t5 = make_tex(d, MTLPixelFormatBGRA8Unorm_sRGB, 5, 5, NO, &p5);
      id<MTLTexture> t64 = make_tex(d, MTLPixelFormatBGRA8Unorm_sRGB, 64, 64, NO, &p64);
      MTLClearColor sc = MTLClearColorMake(0.5, 0.2, 0.8, 1.0);
      id<MTLCommandBuffer> cb = [q commandBuffer];
      MTLRenderPassDescriptor *r1 = [MTLRenderPassDescriptor renderPassDescriptor];
      r1.colorAttachments[0].texture = t5; r1.colorAttachments[0].loadAction = MTLLoadActionClear; r1.colorAttachments[0].storeAction = MTLStoreActionStore; r1.colorAttachments[0].clearColor = sc;
      [[cb renderCommandEncoderWithDescriptor:r1] endEncoding];
      MTLRenderPassDescriptor *r2 = [MTLRenderPassDescriptor renderPassDescriptor];
      r2.colorAttachments[0].texture = t64; r2.colorAttachments[0].loadAction = MTLLoadActionClear; r2.colorAttachments[0].storeAction = MTLStoreActionStore; r2.colorAttachments[0].clearColor = sc;
      [[cb renderCommandEncoderWithDescriptor:r2] endEncoding];
      id<MTLBuffer> b5 = [d newBufferWithLength:p5 * 5 options:MTLResourceStorageModeShared];
      id<MTLBuffer> b64 = [d newBufferWithLength:p64 * 64 options:MTLResourceStorageModeShared];
      id<MTLBlitCommandEncoder> bl = [cb blitCommandEncoder];
      [bl copyFromTexture:t5 sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(5,5,1) toBuffer:b5 destinationOffset:0 destinationBytesPerRow:p5 destinationBytesPerImage:p5*5];
      [bl copyFromTexture:t64 sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(64,64,1) toBuffer:b64 destinationOffset:0 destinationBytesPerRow:p64 destinationBytesPerImage:p64*64];
      [bl endEncoding]; [cb commit]; [cb waitUntilCompleted];
      uint32_t refPx = ((uint32_t *)b64.contents)[0];
      int srgb_bad = 0;
      for (int y = 0; y < 5; y++) for (int x = 0; x < 5; x++) {
        uint32_t got = ((uint32_t *)((uint8_t *)b5.contents + y * p5))[x];
        if (abs((int)(got & 0xff) - (int)(refPx & 0xff)) > 1 ||
            abs((int)((got>>8)&0xff) - (int)((refPx>>8)&0xff)) > 1 ||
            abs((int)((got>>16)&0xff) - (int)((refPx>>16)&0xff)) > 1 ||
            ((got>>24)&0xff) != ((refPx>>24)&0xff)) srgb_bad++;
      }
      printf("SRGB_5x5 bad=%d got0=0x%08x ref64=0x%08x\n", srgb_bad, ((uint32_t*)b5.contents)[0], refPx);
      if (srgb_bad) fails++;
    }

    // 3. MRT (2 distinct attachments + depth) + ParallelRenderCommandEncoder
    {
      int p0 = 0, p1 = 0;
      id<MTLTexture> t0 = make_tex(d, MTLPixelFormatBGRA8Unorm, 5, 5, NO, &p0);
      MTLTextureDescriptor *td1 = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA16Float width:5 height:5 mipmapped:NO];
      td1.storageMode = MTLStorageModePrivate; td1.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
      id<MTLTexture> t1 = [d newTextureWithDescriptor:td1]; p1 = 256;
      MTLTextureDescriptor *tdz = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatDepth32Float width:5 height:5 mipmapped:NO];
      tdz.storageMode = MTLStorageModePrivate; tdz.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
      id<MTLTexture> tz = [d newTextureWithDescriptor:tdz];

      id<MTLCommandBuffer> cb = [q commandBuffer];
      MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
      rp.colorAttachments[0].texture = t0; rp.colorAttachments[0].loadAction = MTLLoadActionClear; rp.colorAttachments[0].storeAction = MTLStoreActionStore;
      rp.colorAttachments[0].clearColor = MTLClearColorMake(0.25, 0.5, 0.75, 1.0);
      rp.colorAttachments[1].texture = t1; rp.colorAttachments[1].loadAction = MTLLoadActionClear; rp.colorAttachments[1].storeAction = MTLStoreActionStore;
      rp.colorAttachments[1].clearColor = MTLClearColorMake(0.8, 0.2, 0.4, 1.0);
      rp.depthAttachment.texture = tz; rp.depthAttachment.loadAction = MTLLoadActionClear; rp.depthAttachment.storeAction = MTLStoreActionStore; rp.depthAttachment.clearDepth = 0.625;
      id<MTLParallelRenderCommandEncoder> pe = [cb parallelRenderCommandEncoderWithDescriptor:rp];
      [[pe renderCommandEncoder] endEncoding];
      [pe endEncoding];
      id<MTLBuffer> b0 = [d newBufferWithLength:p0 * 5 options:MTLResourceStorageModeShared];
      id<MTLBuffer> bz = [d newBufferWithLength:256 * 5 options:MTLResourceStorageModeShared];
      id<MTLBlitCommandEncoder> bl = [cb blitCommandEncoder];
      [bl copyFromTexture:t0 sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(5,5,1) toBuffer:b0 destinationOffset:0 destinationBytesPerRow:p0 destinationBytesPerImage:p0*5];
      [bl copyFromTexture:tz sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(5,5,1) toBuffer:bz destinationOffset:0 destinationBytesPerRow:256 destinationBytesPerImage:256*5];
      [bl endEncoding];
      [cb commit]; [cb waitUntilCompleted];
      uint32_t exp0 = expected_bgra(MTLClearColorMake(0.25, 0.5, 0.75, 1.0));
      int mrt_bad = 0;
      for (int y = 0; y < 5; y++) for (int x = 0; x < 5; x++) {
        if (((uint32_t *)((uint8_t *)b0.contents + y * p0))[x] != exp0) mrt_bad++;
        if (fabsf(((float *)((uint8_t *)bz.contents + y * 256))[x] - 0.625f) > 1e-4f) mrt_bad++;
      }
      printf("MRT_PARALLEL_5x5 bad=%d\n", mrt_bad);
      if (mrt_bad) fails++;
    }

    // 4. 1080p standard resolution fast-path check (passes count must NOT increase!)
    uint64_t pBefore = 0, aBefore = 0, fBefore = 0, pAfter = 0, aAfter = 0, fAfter = 0;
    cfStats(&pBefore, &aBefore, &fBefore);
    {
      int p1080 = 0;
      id<MTLTexture> t1080 = make_tex(d, MTLPixelFormatBGRA8Unorm, 1920, 1080, NO, &p1080);
      double times[60];
      for (int i = 0; i < 60; i++) @autoreleasepool {
        id<MTLCommandBuffer> cb = [q commandBuffer];
        MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
        rp.colorAttachments[0].texture = t1080; rp.colorAttachments[0].loadAction = MTLLoadActionClear; rp.colorAttachments[0].storeAction = MTLStoreActionStore;
        rp.colorAttachments[0].clearColor = MTLClearColorMake(1, 1, 1, 1);
        [[cb renderCommandEncoderWithDescriptor:rp] endEncoding];
        [cb commit]; [cb waitUntilCompleted];
        times[i] = (cb.GPUEndTime - cb.GPUStartTime) * 1000.0;
      }
      cfStats(&pAfter, &aAfter, &fAfter);
      // Simple sort for p50/p99
      for (int i = 0; i < 60; i++) for (int j = i + 1; j < 60; j++) if (times[j] < times[i]) { double tmp = times[i]; times[i] = times[j]; times[j] = tmp; }
      printf("HD1080P_FASTPATH gpu_p50_ms=%.4f gpu_p99_ms=%.4f cf_passes_delta=%llu\n", times[30], times[59], pAfter - pBefore);
      if (pAfter != pBefore) fails++;
    }

    printf("EXTENDED_CLEAR_SUMMARY grid_cases=%d total_fails=%d cf_passes=%llu cf_atts=%llu cf_fallbacks=%llu\n",
           grid_cases, fails, pAfter, aAfter, fAfter);
    return fails ? 1 : 0;
  }
}
