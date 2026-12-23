#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/message.h>
#import <dlfcn.h>
#import <mach/mach.h>
#import <stdio.h>
#import <stdint.h>
#import <string.h>

typedef void (*xedrv_stats_fn)(uint64_t*, uint64_t*, uint64_t*, uint64_t*,
                               uint64_t*, uint64_t*, uint64_t*, uint64_t*,
                               uint64_t*, uint64_t*);
typedef void (*xedrv_stats_v23_fn)(uint64_t*,
                                   uint64_t*, uint64_t*,
                                   uint64_t*, uint64_t*,
                                   uint64_t*, uint64_t*);

static void get_mem_mb(double *rss_mb, double *phys_mb) {
  mach_task_basic_info_data_t bi;
  mach_msg_type_number_t cnt = MACH_TASK_BASIC_INFO_COUNT;
  if (task_info(mach_task_self(), MACH_TASK_BASIC_INFO, (task_info_t)&bi, &cnt) == KERN_SUCCESS) {
    *rss_mb = (double)bi.resident_size / (1024.0 * 1024.0);
  } else {
    *rss_mb = -1.0;
  }
  task_vm_info_data_t vi;
  mach_msg_type_number_t vcnt = TASK_VM_INFO_COUNT;
  if (task_info(mach_task_self(), TASK_VM_INFO, (task_info_t)&vi, &vcnt) == KERN_SUCCESS) {
    *phys_mb = (double)vi.phys_footprint / (1024.0 * 1024.0);
  } else {
    *phys_mb = -1.0;
  }
}

static uint8_t pattern_byte(size_t idx, uint32_t seed) {
  return (uint8_t)(((idx * 131u) ^ (idx >> 5) ^ seed) & 0xFFu);
}

int main(void) {
  @autoreleasepool {
    id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
    if (!dev) {
      fprintf(stderr, "FATAL: no Metal device\n");
      return 1;
    }
    id<MTLCommandQueue> q = [dev newCommandQueue];
    if (!q) {
      fprintf(stderr, "FATAL: no command queue\n");
      return 1;
    }

    // Trigger bundle load before dlsym lookup
    {
      id<MTLCommandBuffer> cb = [q commandBuffer];
      [cb commit];
      [cb waitUntilCompleted];
    }

    xedrv_stats_fn fn_stats = (xedrv_stats_fn)dlsym(dlopen("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib",RTLD_NOLOAD|RTLD_LAZY), "xedrv_get_cache_stats");
    xedrv_stats_v23_fn fn_stats_v23 = (xedrv_stats_v23_fn)dlsym(dlopen("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib",RTLD_NOLOAD|RTLD_LAZY), "xedrv_get_cache_stats_v23");
    if (!fn_stats || !fn_stats_v23) {
      fprintf(stderr, "FATAL: missing libxedrv v23 symbols (stats=%p v23=%p)\n", (void*)fn_stats, (void*)fn_stats_v23);
      return 2;
    }
    printf("DEVICE=%s\n", dev.name.UTF8String);
    printf("SYMBOLS_OK=1\n");

    int failures = 0;

    // ------------------------------------------------------------------
    // PART 1: 30-case multi-size/offset aligned copy matrix (all 3 tiers)
    // ------------------------------------------------------------------
    struct CopyCase {
      size_t src_off;
      size_t dst_off;
      size_t len;
    };
    const struct CopyCase cases[30] = {
      // Tier 0 (<= 64 KiB - 64)
      {0,      0,       64},
      {0,      64,      256},
      {13,     77,      1023},
      {64,     128,     4096},
      {128,    256,     16384},
      {5,      69,      32767},
      {0,      0,       65472},
      {19,     147,     65472},
      {64,     64,      8192},
      {3,      131,     49151},
      // Tier 1 (> 64 KiB - 64, <= 512 KiB - 64)
      {0,      0,       65536},
      {0,      64,      65537},
      {17,     81,      131072},
      {64,     192,     200000},
      {31,     95,      262144},
      {0,      128,     393216},
      {9,      73,      524224},
      {64,     64,      524224},
      {128,    256,     300001},
      {7,      135,     450000},
      // Tier 2 (> 512 KiB - 64, multi-chunk up to 5 MiB + 17)
      {0,      0,       524288},
      {0,      64,      524305},
      {11,     75,      786432},
      {64,     128,     1048576},
      {0,      256,     1048593},
      {23,     87,      1572864},
      {64,     192,     2097152},
      {5,      69,      3145745},
      {0,      64,      4194304},
      {17,     81,      5242897} // 5 MiB + 17
    };

    const size_t maxBuf = 6u * 1024u * 1024u;
    id<MTLBuffer> src = [dev newBufferWithLength:maxBuf options:MTLResourceStorageModeShared];
    id<MTLBuffer> dst = [dev newBufferWithLength:maxBuf options:MTLResourceStorageModeShared];
    uint8_t *sp = (uint8_t*)src.contents;
    uint8_t *dp = (uint8_t*)dst.contents;

    int copy_errs = 0;
    for (int i = 0; i < 30; i++) {
      const struct CopyCase c = cases[i];
      uint32_t seed = 0x100u + (uint32_t)i * 17u;
      for (size_t k = 0; k < c.len; k++) {
        sp[c.src_off + k] = pattern_byte(k, seed);
      }
      // Sentinel bytes before and after dst range
      if (c.dst_off > 0) dp[c.dst_off - 1] = 0xA5;
      dp[c.dst_off + c.len] = 0x5A;
      memset(dp + c.dst_off, 0xCC, c.len);

      id<MTLCommandBuffer> cb = [q commandBuffer];
      id<MTLBlitCommandEncoder> blit = [cb blitCommandEncoder];
      [blit copyFromBuffer:src sourceOffset:c.src_off toBuffer:dst destinationOffset:c.dst_off size:c.len];
      [blit endEncoding];
      [cb commit];
      [cb waitUntilCompleted];

      int ok = 1;
      if (c.dst_off > 0 && dp[c.dst_off - 1] != 0xA5) ok = 0;
      if (dp[c.dst_off + c.len] != 0x5A) ok = 0;
      for (size_t k = 0; k < c.len && ok; k++) {
        if (dp[c.dst_off + k] != pattern_byte(k, seed)) ok = 0;
      }
      if (!ok) {
        copy_errs++;
        fprintf(stderr, "COPY_CASE_FAIL idx=%d so=%zu do=%zu len=%zu\n", i, c.src_off, c.dst_off, c.len);
      }
    }

    // 4x concurrent 4 MiB aligned copies in flight simultaneously
    const size_t c4sz = 4u * 1024u * 1024u;
    id<MTLBuffer> csrc[4], cdst[4];
    id<MTLCommandBuffer> ccb[4];
    for (int i = 0; i < 4; i++) {
      csrc[i] = [dev newBufferWithLength:c4sz + 256 options:MTLResourceStorageModeShared];
      cdst[i] = [dev newBufferWithLength:c4sz + 256 options:MTLResourceStorageModeShared];
      uint8_t *p = (uint8_t*)csrc[i].contents;
      uint32_t seed = 0x700u + (uint32_t)i * 31u;
      for (size_t k = 0; k < c4sz; k++) p[64 + k] = pattern_byte(k, seed);
      memset(cdst[i].contents, 0xEE, c4sz + 256);
    }
    for (int i = 0; i < 4; i++) {
      ccb[i] = [q commandBuffer];
      id<MTLBlitCommandEncoder> blit = [ccb[i] blitCommandEncoder];
      [blit copyFromBuffer:csrc[i] sourceOffset:64 toBuffer:cdst[i] destinationOffset:128 size:c4sz];
      [blit endEncoding];
      [ccb[i] commit];
    }
    int conc_errs = 0;
    for (int i = 0; i < 4; i++) {
      [ccb[i] waitUntilCompleted];
      uint8_t *p = (uint8_t*)cdst[i].contents;
      uint32_t seed = 0x700u + (uint32_t)i * 31u;
      for (size_t k = 0; k < c4sz; k++) {
        if (p[128 + k] != pattern_byte(k, seed)) { conc_errs++; break; }
      }
    }

    uint64_t ph, pm, pe, pc, th, tm, ti, tp, bc, bb;
    uint64_t ptr, t0h, t0m, t1h, t1m, t2h, t2m;
    fn_stats(&ph, &pm, &pe, &pc, &th, &tm, &ti, &tp, &bc, &bb);
    fn_stats_v23(&ptr, &t0h, &t0m, &t1h, &t1m, &t2h, &t2m);
    printf("PART1_COPY_MATRIX cases=30 copy_errs=%d conc4x4M_errs=%d b2b_calls=%llu b2b_bytes=%llu tmp_inflight=%llu tmp_peak=%llu\n",
           copy_errs, conc_errs, bc, bb, ti, tp);
    printf("PART1_TIERS t0=%llu/%llu t1=%llu/%llu t2=%llu/%llu (sum_hits=%llu vs tmp_hits=%llu, sum_miss=%llu vs tmp_miss=%llu)\n",
           t0h, t0m, t1h, t1m, t2h, t2m, t0h+t1h+t2h, th, t0m+t1m+t2m, tm);
    if (copy_errs || conc_errs || ti != 0 || t0h == 0 || t1h == 0 || t2h == 0 ||
        (t0h + t1h + t2h) != th || (t0m + t1m + t2m) != tm) {
      failures++;
    }

    // ------------------------------------------------------------------
    // PART 2: 80-pattern x 3 repeat scan + 16-pattern hot 2-hit promotion
    // (full 4096-word check on every fill + pure pat_evicts vs transient_reuses)
    // ------------------------------------------------------------------
    SEL sel_fill4 = sel_registerName("fillBuffer:range:pattern4:");
    const size_t fillBytes = 16384; // 4096 uint32 words
    id<MTLBuffer> fbuf = [dev newBufferWithLength:fillBytes options:MTLResourceStorageModeShared];
    int repeat_errs = 0;
    for (int rep = 0; rep < 3; rep++) {
      for (uint32_t i = 0; i < 80; i++) {
        @autoreleasepool {
          uint32_t pat4 = 0xA0000001u + i;
          memset(fbuf.contents, 0x55, fillBytes);
          id<MTLCommandBuffer> cb = [q commandBuffer];
          id<MTLBlitCommandEncoder> blit = [cb blitCommandEncoder];
          if ([blit respondsToSelector:sel_fill4]) {
            ((void(*)(id, SEL, id, NSRange, uint32_t))objc_msgSend)(blit, sel_fill4, fbuf, NSMakeRange(0, fillBytes), pat4);
          } else {
            fprintf(stderr, "FATAL: blit encoder does not respond to fillBuffer:range:pattern4:\n");
            return 3;
          }
          [blit endEncoding];
          [cb commit];
          [cb waitUntilCompleted];
          const uint32_t *w = (const uint32_t*)fbuf.contents;
          for (size_t k = 0; k < fillBytes / 4; k++) {
            if (w[k] != pat4) { repeat_errs++; break; }
          }
        }
      }
    }
    // Now trigger genuine 2-hit promotion (within XE_PAT_RECENT_MISS_MAX=16) for 16 hot patterns
    for (uint32_t i = 0; i < 16; i++) {
      uint32_t pat4 = 0xB0000001u + i;
      for (int hit = 0; hit < 2; hit++) {
        @autoreleasepool {
          memset(fbuf.contents, 0x55, fillBytes);
          id<MTLCommandBuffer> cb = [q commandBuffer];
          id<MTLBlitCommandEncoder> blit = [cb blitCommandEncoder];
          ((void(*)(id, SEL, id, NSRange, uint32_t))objc_msgSend)(blit, sel_fill4, fbuf, NSMakeRange(0, fillBytes), pat4);
          [blit endEncoding];
          [cb commit];
          [cb waitUntilCompleted];
          const uint32_t *w = (const uint32_t*)fbuf.contents;
          for (size_t k = 0; k < fillBytes / 4; k++) {
            if (w[k] != pat4) { repeat_errs++; break; }
          }
        }
      }
    }

    fn_stats(&ph, &pm, &pe, &pc, &th, &tm, &ti, &tp, &bc, &bb);
    fn_stats_v23(&ptr, &t0h, &t0m, &t1h, &t1m, &t2h, &t2m);
    uint64_t evicts_after_part2 = pe;
    printf("PART2_REPEAT_FILL scan=80x3 hot2hit=16x2 words_per_fill=4096 repeat_errs=%d pat_hits=%llu pat_misses=%llu pat_evicts=%llu pat_transient_reuses=%llu pat_cached=%llu\n",
           repeat_errs, ph, pm, pe, ptr, pc);
    if (repeat_errs != 0 || pc != 32 || pe != 16) {
      failures++;
    }

    // ------------------------------------------------------------------
    // PART 3: Sustained 10,000 unique pattern4 memory-plateau proof
    // ------------------------------------------------------------------
    double rss0, phys0, rss1k = 0, phys1k = 0, rss3k = 0, phys3k = 0, rss6k = 0, phys6k = 0, rss10k = 0, phys10k = 0;
    get_mem_mb(&rss0, &phys0);
    printf("PLATEAU_CHECKPOINT n=0 rss_mb=%.2f phys_mb=%.2f pat_evicts=%llu pat_transient_reuses=%llu pat_cached=%llu\n",
           rss0, phys0, pe, ptr, pc);

    int plateau_word_errs = 0;
    int plateau_checked = 0;
    // Use 4 buffers pipelined per batch so completion handlers recycle cleanly and keep GPU busy
    id<MTLBuffer> pbufs[4];
    for (int i = 0; i < 4; i++) {
      pbufs[i] = [dev newBufferWithLength:fillBytes options:MTLResourceStorageModeShared];
    }

    for (uint32_t base = 0; base < 10000; base += 4) {
      @autoreleasepool {
        id<MTLCommandBuffer> cbs[4];
        uint32_t pats[4];
        for (int j = 0; j < 4; j++) {
          pats[j] = 0xC0000001u + base + (uint32_t)j;
          cbs[j] = [q commandBuffer];
          id<MTLBlitCommandEncoder> blit = [cbs[j] blitCommandEncoder];
          ((void(*)(id, SEL, id, NSRange, uint32_t))objc_msgSend)(blit, sel_fill4, pbufs[j], NSMakeRange(0, fillBytes), pats[j]);
          [blit endEncoding];
          [cbs[j] commit];
        }
        for (int j = 0; j < 4; j++) {
          [cbs[j] waitUntilCompleted];
          uint32_t idx = base + (uint32_t)j + 1;
          if ((idx % 100) == 0 || idx == 10000) {
            plateau_checked++;
            const uint32_t *w = (const uint32_t*)pbufs[j].contents;
            for (size_t k = 0; k < fillBytes / 4; k++) {
              if (w[k] != pats[j]) { plateau_word_errs++; break; }
            }
          }
        }
      }
      uint32_t done = base + 4;
      if (done == 1000 || done == 3000 || done == 6000 || done == 10000) {
        double r, p;
        get_mem_mb(&r, &p);
        fn_stats(&ph, &pm, &pe, &pc, &th, &tm, &ti, &tp, &bc, &bb);
        fn_stats_v23(&ptr, &t0h, &t0m, &t1h, &t1m, &t2h, &t2m);
        printf("PLATEAU_CHECKPOINT n=%u rss_mb=%.2f phys_mb=%.2f pat_evicts=%llu pat_transient_reuses=%llu pat_misses=%llu pat_cached=%llu\n",
               done, r, p, pe, ptr, pm, pc);
        if (done == 1000) { rss1k = r; phys1k = p; }
        else if (done == 3000) { rss3k = r; phys3k = p; }
        else if (done == 6000) { rss6k = r; phys6k = p; }
        else if (done == 10000) { rss10k = r; phys10k = p; }
      }
    }

    fn_stats(&ph, &pm, &pe, &pc, &th, &tm, &ti, &tp, &bc, &bb);
    fn_stats_v23(&ptr, &t0h, &t0m, &t1h, &t1m, &t2h, &t2m);
    uint64_t evicts_during_unique = pe - evicts_after_part2;
    double rss_drift_3k_10k = rss10k - rss3k;
    double phys_drift_3k_10k = phys10k - phys3k;
    printf("PART3_SUMMARY unique_patterns=10000 checked_full_4096w=%d word_errs=%d evicts_during_unique=%llu transient_reuses=%llu rss_1k_3k_6k_10k=%.2f/%.2f/%.2f/%.2f phys_1k_3k_6k_10k=%.2f/%.2f/%.2f/%.2f rss_3k_to_10k_mb=%+.2f phys_3k_to_10k_mb=%+.2f\n",
           plateau_checked, plateau_word_errs, evicts_during_unique, ptr,
           rss1k, rss3k, rss6k, rss10k, phys1k, phys3k, phys6k, phys10k,
           rss_drift_3k_10k, phys_drift_3k_10k);

    if (plateau_word_errs != 0 || evicts_during_unique != 0 || ptr < 9900 || pc != 32 ||
        rss_drift_3k_10k > 4.0 || phys_drift_3k_10k > 4.0) {
      failures++;
    }

    printf("RESULT=%s failures=%d\n", failures == 0 ? "PASS" : "FAIL", failures);
    return failures == 0 ? 0 : 10;
  }
}
