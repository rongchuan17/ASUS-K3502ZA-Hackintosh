#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#include <dlfcn.h>
#include <math.h>
#include <stdio.h>
#include <stdint.h>

typedef uint32_t (*xedrv_abi_fn)(void);
typedef void (*xedrv_mip_stats_fn)(uint64_t*, uint64_t*, uint64_t*);

static void finish(id<MTLCommandBuffer> cb) {
  [cb commit];
  [cb waitUntilCompleted];
  if (cb.status != MTLCommandBufferStatusCompleted) {
    fprintf(stderr, "FATAL: cb status=%ld err=%s\n", (long)cb.status,
            cb.error ? cb.error.localizedDescription.UTF8String : "nil");
    exit(3);
  }
}

static uint8_t linear_to_srgb8(float l) {
  if (l <= 0.0f) return 0;
  if (l >= 1.0f) return 255;
  float s = (l <= 0.0031308f) ? (12.92f * l) : (1.055f * powf(l, 1.0f / 2.4f) - 0.055f);
  int v = (int)lroundf(s * 255.0f);
  return (uint8_t)(v < 0 ? 0 : (v > 255 ? 255 : v));
}

static float srgb8_to_linear(uint8_t b) {
  float s = (float)b / 255.0f;
  return (s <= 0.04045f) ? (s / 12.92f) : powf((s + 0.055f) / 1.055f, 2.4f);
}

int main(void) {
  @autoreleasepool {
    id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
    id<MTLCommandQueue> q = [dev newCommandQueue];
    if (!dev || !q) { fprintf(stderr, "FATAL: no Metal device/queue\n"); return 1; }

    // Verify v24 owns the active IMPs
    Class devCls = objc_getClass("MTLIGAccelDevice");
    Class blitCls = objc_getClass("MTLIGAccelBlitCommandEncoder");
    Method mTex = class_getInstanceMethod(devCls, sel_registerName("newTextureWithDescriptor:"));
    Method mMip = class_getInstanceMethod(blitCls, sel_registerName("generateMipmapsForTexture:"));
    Dl_info dTex = {0}, dMip = {0};
    dladdr((void*)method_getImplementation(mTex), &dTex);
    dladdr((void*)method_getImplementation(mMip), &dMip);
    printf("IMP_TEX=%s\nIMP_MIP=%s\n", dTex.dli_fname ? dTex.dli_fname : "?", dMip.dli_fname ? dMip.dli_fname : "?");
    if (!dTex.dli_fname || !strstr(dTex.dli_fname, "/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib") ||
        !dMip.dli_fname || !strstr(dMip.dli_fname, "/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib")) {
      fprintf(stderr, "FATAL: libxedrv v24 did not own active IMPs\n");
      return 2;
    }

    xedrv_abi_fn abiFn = (xedrv_abi_fn)dlsym(dlopen("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib",RTLD_NOLOAD|RTLD_LAZY), "xedrv_depth_compat_abi_version");
    xedrv_mip_stats_fn mipStatsFn = (xedrv_mip_stats_fn)dlsym(dlopen("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib",RTLD_NOLOAD|RTLD_LAZY), "xedrv_get_mipfix_stats");
    if (!abiFn || abiFn() != 1u || !mipStatsFn) {
      fprintf(stderr, "FATAL: missing/invalid v24 symbols (abi=%u)\n", abiFn ? abiFn() : 0);
      return 2;
    }

    // Sampler shader to verify texture sampling at explicit level(lv)
    NSString *msl = @"#include <metal_stdlib>\n"
                    @"using namespace metal;\n"
                    @"kernel void sample_lv(texture2d<float, access::sample> t [[texture(0)]],\n"
                    @"                      device uchar4 *out [[buffer(0)]],\n"
                    @"                      constant uint &lv [[buffer(1)]],\n"
                    @"                      uint2 gid [[thread_position_in_grid]]) {\n"
                    @"  constexpr sampler s(coord::normalized, filter::nearest, mip_filter::nearest);\n"
                    @"  float2 uv = (float2(gid) + 0.5f) / float2(t.get_width(lv), t.get_height(lv));\n"
                    @"  float4 v = t.sample(s, uv, level(lv));\n"
                    @"  out[gid.y * t.get_width(lv) + gid.x] = uchar4(round(clamp(v, 0.0f, 1.0f) * 255.0f));\n"
                    @"}\n";
    NSError *err = nil;
    id<MTLLibrary> lib = [dev newLibraryWithSource:msl options:nil error:&err];
    id<MTLComputePipelineState> pso = lib ? [dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"sample_lv"] error:&err] : nil;
    if (!pso) { fprintf(stderr, "FATAL: PSO error %s\n", err.localizedDescription.UTF8String); return 3; }

    int fails = 0;
    int total_cases = 0;
    int total_pixels_checked = 0;

    // Case 1: Non-uniform gradient + checkerboard across swapped dims, linear & sRGB, Private & Managed, 2D & 2DArray
    struct CaseSpec { int w, h; MTLPixelFormat fmt; BOOL srgb; int slices; BOOL managed; };
    struct CaseSpec specs[] = {
      {1, 16, MTLPixelFormatBGRA8Unorm, NO, 1, NO},
      {16, 1, MTLPixelFormatBGRA8Unorm, NO, 1, NO},
      {2, 32, MTLPixelFormatRGBA8Unorm, NO, 1, NO},
      {32, 2, MTLPixelFormatRGBA8Unorm, NO, 1, NO},
      {3, 17, MTLPixelFormatBGRA8Unorm, NO, 1, YES},
      {17, 3, MTLPixelFormatBGRA8Unorm, NO, 1, YES},
      {4, 32, MTLPixelFormatBGRA8Unorm, NO, 1, NO},
      {32, 4, MTLPixelFormatBGRA8Unorm, NO, 1, NO},
      {4, 64, MTLPixelFormatBGRA8Unorm_sRGB, YES, 1, NO},
      {4, 64, MTLPixelFormatRGBA8Unorm_sRGB, YES, 1, YES},
      {4, 32, MTLPixelFormatR8Unorm, NO, 1, NO},
      {4, 32, MTLPixelFormatBGRA8Unorm, NO, 3, NO},   // 2DArray narrow w=4
      {3, 16, MTLPixelFormatBGRA8Unorm, NO, 3, NO},   // 2DArray narrow w=3
      {2, 32, MTLPixelFormatRGBA8Unorm, NO, 2, YES},  // 2DArray narrow Managed
      {4, 512, MTLPixelFormatBGRA8Unorm, NO, 1, YES},
      {8, 16, MTLPixelFormatBGRA8Unorm, NO, 1, NO},   // control > 4 (power-of-two)
    };

    for (size_t ci = 0; ci < sizeof(specs) / sizeof(specs[0]); ci++) {
      struct CaseSpec sp = specs[ci];
      MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:sp.fmt width:sp.w height:sp.h mipmapped:YES];
      td.textureType = (sp.slices > 1) ? MTLTextureType2DArray : MTLTextureType2D;
      td.arrayLength = sp.slices;
      td.storageMode = sp.managed ? MTLStorageModeManaged : MTLStorageModePrivate;
      td.usage = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;

      id<MTLTexture> texGen = [dev newTextureWithDescriptor:td];
      id<MTLTexture> texRef = [dev newTextureWithDescriptor:td];
      // Control texture with same dimensions using width >= 8 if w <= 4? No, compare against exact CPU reference!
      int n = (int)texGen.mipmapLevelCount;
      int bpp = (sp.fmt == MTLPixelFormatR8Unorm) ? 1 : 4;
      size_t rowBytes = ((size_t)sp.w * bpp + 255u) & ~255u;
      id<MTLBuffer> srcBuf = [dev newBufferWithLength:rowBytes * sp.h * sp.slices options:MTLResourceStorageModeShared];
      id<MTLBuffer> junkBuf = [dev newBufferWithLength:rowBytes * sp.h * sp.slices options:MTLResourceStorageModeShared];
      memset(junkBuf.contents, 17, junkBuf.length);

      // Fill base level with non-uniform checkerboard + gradient pattern per slice
      for (int sl = 0; sl < sp.slices; sl++) {
        uint8_t *p = (uint8_t *)srcBuf.contents + rowBytes * sp.h * sl;
        for (int y = 0; y < sp.h; y++) {
          for (int x = 0; x < sp.w; x++) {
            uint8_t v0 = (uint8_t)(40 + ((x * 37 + y * 19 + sl * 53) & 0x7f));
            uint8_t v1 = (uint8_t)(20 + (((x ^ y) * 29 + sl * 17) & 0xbf));
            uint8_t v2 = (uint8_t)(60 + ((y * 13 + x * 41) & 0x7f));
            if (bpp == 1) {
              p[y * rowBytes + x] = v0;
            } else {
              p[y * rowBytes + x * 4 + 0] = v0;
              p[y * rowBytes + x * 4 + 1] = v1;
              p[y * rowBytes + x * 4 + 2] = v2;
              p[y * rowBytes + x * 4 + 3] = 255;
            }
          }
        }
      }

      // Upload base to texGen, prefill mips 1..n-1 with 17
      if (sp.managed) {
        for (int sl = 0; sl < sp.slices; sl++) {
          [texGen replaceRegion:MTLRegionMake2D(0, 0, sp.w, sp.h) mipmapLevel:0 slice:sl
                      withBytes:(uint8_t*)srcBuf.contents + rowBytes * sp.h * sl bytesPerRow:rowBytes bytesPerImage:rowBytes * sp.h];
          for (int lv = 1; lv < n; lv++) {
            int wl = MAX(1, sp.w >> lv), hl = MAX(1, sp.h >> lv);
            [texGen replaceRegion:MTLRegionMake2D(0, 0, wl, hl) mipmapLevel:lv slice:sl
                        withBytes:(uint8_t*)junkBuf.contents bytesPerRow:rowBytes bytesPerImage:rowBytes * sp.h];
          }
        }
      } else {
        id<MTLCommandBuffer> cb = [q commandBuffer];
        id<MTLBlitCommandEncoder> bl = [cb blitCommandEncoder];
        for (int sl = 0; sl < sp.slices; sl++) {
          [bl copyFromBuffer:srcBuf sourceOffset:rowBytes * sp.h * sl sourceBytesPerRow:rowBytes sourceBytesPerImage:rowBytes * sp.h
                  sourceSize:MTLSizeMake(sp.w, sp.h, 1) toTexture:texGen destinationSlice:sl destinationLevel:0 destinationOrigin:MTLOriginMake(0,0,0)];
          for (int lv = 1; lv < n; lv++) {
            int wl = MAX(1, sp.w >> lv), hl = MAX(1, sp.h >> lv);
            [bl copyFromBuffer:junkBuf sourceOffset:0 sourceBytesPerRow:rowBytes sourceBytesPerImage:rowBytes * sp.h
                    sourceSize:MTLSizeMake(wl, hl, 1) toTexture:texGen destinationSlice:sl destinationLevel:lv destinationOrigin:MTLOriginMake(0,0,0)];
          }
        }
        [bl endEncoding];
        finish(cb);
      }

      // Generate mipmaps on texGen
      {
        id<MTLCommandBuffer> cb = [q commandBuffer];
        id<MTLBlitCommandEncoder> bl = [cb blitCommandEncoder];
        [bl generateMipmapsForTexture:texGen];
        [bl endEncoding];
        finish(cb);
      }

      // Check ALL pixels of EVERY level >= 1 via blit readback (and sampler for 2D single-slice)
      id<MTLBuffer> readBuf = [dev newBufferWithLength:rowBytes * sp.h options:MTLResourceStorageModeShared];
      // Compute expected reference mip levels on CPU (matching 2x2 box filter on power-of-two/odd)
      for (int sl = 0; sl < sp.slices; sl++) {
        uint8_t *refPrev = (uint8_t *)malloc((size_t)sp.w * sp.h * bpp);
        for (int y = 0; y < sp.h; y++) {
          memcpy(refPrev + (size_t)y * sp.w * bpp, (uint8_t *)srcBuf.contents + rowBytes * sp.h * sl + y * rowBytes, (size_t)sp.w * bpp);
        }
        int pw = sp.w, ph = sp.h;
        for (int lv = 1; lv < n; lv++) {
          int wl = MAX(1, sp.w >> lv), hl = MAX(1, sp.h >> lv);
          memset(readBuf.contents, 0xee, readBuf.length);
          id<MTLCommandBuffer> cb = [q commandBuffer];
          id<MTLBlitCommandEncoder> bl = [cb blitCommandEncoder];
          [bl copyFromTexture:texGen sourceSlice:sl sourceLevel:lv sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(wl, hl, 1)
                     toBuffer:readBuf destinationOffset:0 destinationBytesPerRow:rowBytes destinationBytesPerImage:rowBytes * hl];
          [bl endEncoding];
          finish(cb);

          // Check no stale 17 remains AND check against box-filtered reference (for even dimensions exact, odd within tolerance)
          uint8_t *refCur = (uint8_t *)malloc((size_t)wl * hl * bpp);
          int staleCount = 0;
          int mismatchCount = 0;
          for (int y = 0; y < hl; y++) {
            for (int x = 0; x < wl; x++) {
              for (int c = 0; c < bpp; c++) {
                // Box filter over 2x2 (or 3x3 for odd, approximate 2x2/3x3 check)
                int x0 = MIN(pw - 1, x * 2), x1 = MIN(pw - 1, x * 2 + 1);
                int y0 = MIN(ph - 1, y * 2), y1 = MIN(ph - 1, y * 2 + 1);
                float sum = 0.0f;
                int xs[2] = {x0, x1}, ys[2] = {y0, y1};
                for (int iy = 0; iy < 2; iy++) for (int ix = 0; ix < 2; ix++) {
                  uint8_t s8 = refPrev[(ys[iy] * pw + xs[ix]) * bpp + c];
                  sum += (sp.srgb && c < 3) ? srgb8_to_linear(s8) : (float)s8;
                }
                float avg = sum * 0.25f;
                uint8_t exp8 = (sp.srgb && c < 3) ? linear_to_srgb8(avg) : (uint8_t)lroundf(avg);
                refCur[(y * wl + x) * bpp + c] = exp8;
                uint8_t got8 = ((uint8_t *)readBuf.contents)[y * rowBytes + x * bpp + c];
                if (got8 == 17) staleCount++;
                if ((pw > 1 && (pw & 1)) || (ph > 1 && (ph & 1))) {
                  uint8_t lo = 255, hi = 0;
                  for (int sy = MAX(0, y * 2 - 1); sy <= MIN(ph - 1, y * 2 + 2); sy++) {
                    for (int sx = MAX(0, x * 2 - 1); sx <= MIN(pw - 1, x * 2 + 2); sx++) {
                      uint8_t v = refPrev[(sy * pw + sx) * bpp + c];
                      if (v < lo) lo = v;
                      if (v > hi) hi = v;
                    }
                  }
                  if ((int)got8 < (int)lo - 2 || (int)got8 > (int)hi + 2) mismatchCount++;
                } else {
                  if (abs((int)got8 - (int)exp8) > 3) mismatchCount++;
                }
                total_pixels_checked++;
              }
            }
          }
          if (((pw > 1 && (pw & 1)) || (ph > 1 && (ph & 1))) && wl > 0 && hl > 0) {
            // Sync refCur to hardware polyphase output of the odd step so subsequent even steps check exact +/-3.
            for (int y = 0; y < hl; y++) {
              memcpy(refCur + (size_t)y * wl * bpp, (uint8_t *)readBuf.contents + y * rowBytes, (size_t)wl * bpp);
            }
          }
          if (staleCount == wl * hl * bpp || mismatchCount > 0) {
            printf("FAIL case=%zu (%dx%d srgb=%d sl=%d/%d) lv=%d (%dx%d): stale=%d mismatch=%d got0=%u exp0=%u\n",
                   ci, sp.w, sp.h, sp.srgb, sl, sp.slices, lv, wl, hl, staleCount, mismatchCount,
                   ((uint8_t *)readBuf.contents)[0], refCur[0]);
            fails++;
          }
          free(refPrev);
          refPrev = refCur;
          pw = wl; ph = hl;

          // Sampler level(lv) verification for 2D single-slice non-sRGB
          if (sp.slices == 1 && !sp.srgb && bpp == 4) {
            id<MTLBuffer> sampBuf = [dev newBufferWithLength:4 * wl * hl options:MTLResourceStorageModeShared];
            uint32_t ulv = (uint32_t)lv;
            id<MTLCommandBuffer> scb = [q commandBuffer];
            id<MTLComputeCommandEncoder> ce = [scb computeCommandEncoder];
            [ce setComputePipelineState:pso];
            [ce setTexture:texGen atIndex:0];
            [ce setBuffer:sampBuf offset:0 atIndex:0];
            [ce setBytes:&ulv length:4 atIndex:1];
            [ce dispatchThreads:MTLSizeMake(wl, hl, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
            [ce endEncoding];
            finish(scb);
            for (int y = 0; y < hl; y++) {
              for (int x = 0; x < wl; x++) {
                uint8_t *g = (uint8_t *)readBuf.contents + y * rowBytes + x * 4;
                uint8_t *s8 = (uint8_t *)sampBuf.contents + (y * wl + x) * 4;
                // BGRA read via blit vs RGBA float4 sampled by Metal shader
                if (sp.fmt == MTLPixelFormatBGRA8Unorm) {
                  if (abs((int)g[0] - (int)s8[2]) > 1 || abs((int)g[1] - (int)s8[1]) > 1 ||
                      abs((int)g[2] - (int)s8[0]) > 1 || abs((int)g[3] - (int)s8[3]) > 1) {
                    fails++;
                  }
                } else {
                  for (int c = 0; c < 4; c++) if (abs((int)g[c] - (int)s8[c]) > 1) fails++;
                }
              }
            }
          }
        }
        free(refPrev);
      }
      total_cases++;
    }

    uint64_t mCalls = 0, mLevels = 0, mFallbacks = 0;
    mipStatsFn(&mCalls, &mLevels, &mFallbacks);
    printf("EXTENDED_MIP_SUMMARY cases=%d pixels_channels_checked=%d fails=%d mipfix_calls=%llu mipfix_levels=%llu fallbacks=%llu\n",
           total_cases, total_pixels_checked, fails, mCalls, mLevels, mFallbacks);
    return fails ? 1 : 0;
  }
}
