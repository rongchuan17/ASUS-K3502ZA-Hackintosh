#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOSurface/IOSurface.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdint.h>

typedef void (*v49_stats_fn)(uint64_t*, uint64_t*, uint64_t*, uint64_t*, uint64_t*);
typedef void (*v410_stats_fn)(uint64_t*);
typedef void (*v411_stats_fn)(uint64_t*, uint64_t*);
typedef void (*base_stats_fn)(uint64_t*, uint64_t*, uint64_t*);

static id<MTLTexture> make_io_tex(id<MTLDevice> d, int w, int h) {
  int pitch = ((4 * w + 255) / 256) * 256;
  NSDictionary *props = @{(id)kIOSurfaceWidth:@(w),(id)kIOSurfaceHeight:@(h),(id)kIOSurfaceBytesPerElement:@4,(id)kIOSurfaceBytesPerRow:@(pitch),(id)kIOSurfaceAllocSize:@(pitch*h),(id)kIOSurfacePixelFormat:@((OSType)'BGRA')};
  IOSurfaceRef s = IOSurfaceCreate((__bridge CFDictionaryRef)props);
  MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:w height:h mipmapped:NO];
  td.storageMode = MTLStorageModeManaged;
  td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
  id<MTLTexture> t = s ? [d newTextureWithDescriptor:td iosurface:s plane:0] : nil;
  if (s) CFRelease(s);
  return t;
}

int main(void) {
  @autoreleasepool {
    id<MTLDevice> d = MTLCreateSystemDefaultDevice();
    id<MTLCommandQueue> q1 = [d newCommandQueue];
    id<MTLCommandQueue> q2 = [d newCommandQueue];
    void *hStats = NULL;
    const char *sp = getenv("V9MTL_STATS_PATH");
    if (sp && sp[0]) hStats = dlopen(sp, RTLD_NOLOAD | RTLD_LAZY);
    if (!hStats) hStats = dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib", RTLD_NOLOAD | RTLD_LAZY);
    if (!hStats) hStats = RTLD_DEFAULT;
    base_stats_fn baseFn = (base_stats_fn)dlsym(hStats, "v9mtlinitfix_get_stats");
    v49_stats_fn v49Fn = (v49_stats_fn)dlsym(hStats, "v9mtlinitfix_get_v49_stats");
    v410_stats_fn v410Fn = (v410_stats_fn)dlsym(hStats, "v9mtlinitfix_get_v410_stats");
    v411_stats_fn v411Fn = (v411_stats_fn)dlsym(hStats, "v9mtlinitfix_get_v411_stats");
    if (!d || !q1 || !q2 || !baseFn || !v49Fn || !v410Fn || !v411Fn) {
      fprintf(stderr, "FATAL: missing v4.11 symbols\n"); return 1;
    }

    int counts[] = {4};
    int fails = 0;
    int reps=getenv("REPEATS")?atoi(getenv("REPEATS")):1;
    void (*flush)(uint64_t*,uint64_t*)=dlsym(hStats,"v9mtlinitfix_get_dependency_flush_stats");
    if(!flush)return 5;
    setbuf(stdout,NULL);
    const int W = 2880, H = 1620, FRAMES = 16;

    for (int round=0;round<reps;round++)for (size_t ci = 0; ci < sizeof(counts)/sizeof(counts[0]); ci++) {
      int N = counts[ci];
      int skipModes[3] = {0, N / 2, N - 1}; // leave first, middle, or last unsynced
      for (int sm = 0; sm < 3; sm++) {
        int unsyncIdx = skipModes[sm];
        NSMutableArray<id<MTLTexture>> *texs = [NSMutableArray arrayWithCapacity:N];
        for (int i = 0; i < N; i++) [texs addObject:make_io_tex(d, W, H)];
        id<MTLBuffer> readBuf = [d newBufferWithLength:4 * W * H options:MTLResourceStorageModeShared];

        uint64_t b0=0, s0=0, t0=0, sk0=0, th0=0, cb0=0, mw0=0, mt0=0, pr0=0, ov0=0, sp0=0;
        baseFn(&b0, &s0, &t0);
        v49Fn(&sk0, &th0, &cb0, &mw0, &mt0);
        v410Fn(&pr0);
        v411Fn(&ov0, &sp0);

        int pxErrs = 0; uint64_t yes=0,no=0; flush(&yes,&no);
        for (int f = 0; f < FRAMES; f++) @autoreleasepool {
          uint8_t r8 = (uint8_t)(40 + ((f * 19 + N * 7) & 0x7f));
          uint8_t g8 = (uint8_t)(80 + ((f * 13 + sm * 23) & 0x7f));
          uint8_t b8 = (uint8_t)(20 + ((f * 31) & 0x7f));
          uint32_t expBGRA = (0xffu << 24) | ((uint32_t)r8 << 16) | ((uint32_t)g8 << 8) | (uint32_t)b8;

          id<MTLSharedEvent> ev = [d newSharedEvent];
          id<MTLCommandBuffer> cb1 = [q1 commandBuffer];
          for (int i = 0; i < N; i++) {
            MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
            rp.colorAttachments[0].texture = texs[i];
            rp.colorAttachments[0].loadAction = MTLLoadActionClear;
            rp.colorAttachments[0].storeAction = MTLStoreActionStore;
            rp.colorAttachments[0].clearColor = MTLClearColorMake(r8/255.0, g8/255.0, b8/255.0, 1.0);
            [[cb1 renderCommandEncoderWithDescriptor:rp] endEncoding];
          }
          // Synchronize ALL except unsyncIdx
          id<MTLBlitCommandEncoder> bl = [cb1 blitCommandEncoder];
          for (int i = 0; i < N; i++) {
            if (!getenv("ALL_UNSYNC") && i != unsyncIdx) [bl synchronizeResource:texs[i]];
          }
          [bl endEncoding];
          [cb1 encodeSignalEvent:ev value:1];

          id<MTLCommandBuffer> cb2 = [q2 commandBuffer];
          [cb2 encodeWaitForEvent:ev value:1];
          id<MTLBlitCommandEncoder> bl2 = [cb2 blitCommandEncoder];
          [bl2 copyFromTexture:texs[unsyncIdx] sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0)
                    sourceSize:MTLSizeMake(W, H, 1) toBuffer:readBuf destinationOffset:0
           destinationBytesPerRow:4*W destinationBytesPerImage:4*W*H];
          [bl2 endEncoding];
          [cb1 commit];
          [cb2 commit];
          [cb2 waitUntilCompleted];
          [cb1 waitUntilCompleted];
          if (cb1.status != MTLCommandBufferStatusCompleted || cb2.status != MTLCommandBufferStatusCompleted) {
            pxErrs++;
          } else {
            uint32_t *px = (uint32_t *)readBuf.contents;
            for (int k = 0; k < W * H; k++) if (px[k] != expBGRA) { pxErrs++; break; }
          }
        }

        uint64_t b1=0, s1=0, t1=0, sk1=0, th1=0, cb1c=0, mw1=0, mt1=0, pr1=0, ov1=0, sp1=0;
        baseFn(&b1, &s1, &t1);
        v49Fn(&sk1, &th1, &cb1c, &mw1, &mt1);
        v410Fn(&pr1);
        v411Fn(&ov1, &sp1);
        uint64_t dBcs = b1 - b0, dSkips = sk1 - sk0, dPart = pr1 - pr0, dOver = ov1 - ov0;
        printf("RES_SYNC N=%2d unsync_idx=%2d bcs_drains=%llu skips=%llu partial_ret=%llu overflow_ret=%llu px_errs=%d\n",
               N, unsyncIdx, dBcs, dSkips, dPart, dOver, pxErrs);
        uint64_t y1=0,n1=0; flush(&y1,&n1);
        printf("window round=%d N=%d idx=%d drains=%llu skips=%llu throttle=%llu dep_throttle=%llu bypass=%llu ok=%llu failed=%llu px=%d\n",round,N,unsyncIdx,dBcs,dSkips,t1-t0,th1-th0,cb1c-cb0,y1-yes,n1-no,pxErrs);
        if (pxErrs > 0 || dSkips > 0 || dBcs < (uint64_t)FRAMES) fails++;
      }
    }
    printf("EXTENDED_RESOURCES_SUMMARY fails=%d\n", fails);
    return fails ? 1 : 0;
  }
}
