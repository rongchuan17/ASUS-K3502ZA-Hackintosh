from pathlib import Path
import difflib
p=Path('候选/source/libxedrv_v24.m')
old=next(Path('..').glob('68-*/候选/source/libxedrv_v24.m')).read_text()
s=old.replace('libxedrv v25 (derived from v24)','libxedrv v27 (derived from v25)').replace('v25-mipqueue','v27-zero')
a=s.index('static uint64_t g_stat_pat_hits')
s=s[:a]+'''// Entries live for the process lifetime. Publish only after the immutable
// device and retained zero buffer are both set. Other fields stay locked.
static XeDevBlitCache *g_zero_ready[XE_DEV_CACHE_MAX];
static inline id<MTLBuffer> xe_zero_ready(id<MTLDevice> dev) {
  for (int i=0; i<XE_DEV_CACHE_MAX; ++i) {
    XeDevBlitCache *dc=__atomic_load_n(&g_zero_ready[i], __ATOMIC_ACQUIRE);
    if (dc && dc->dev==(void *)dev) return dc->patZero;
  }
  return nil;
}
'''+s[a:]
a=s.index('    os_unfair_lock_lock(&g_patm);',s.index('static id<MTLBuffer> xe_pattern_acquire'))
b=s.index('  BOOL shouldPromote',a)
s=s[:a]+'''    id<MTLBuffer> ready = xe_zero_ready(dev);
    if (ready) {
      __atomic_fetch_add(&g_stat_pat_hits, 1ull, __ATOMIC_RELAXED);
      return [ready retain];
    }
    id<MTLBuffer> fresh = [dev newBufferWithLength:XE_PAT_LEN + 64 options:MTLResourceStorageModeShared | MTLResourceCPUCacheModeWriteCombined];
    if (!fresh) return [xe_zero_ready(dev) retain];
    void *bytes = fresh.contents;
    if (!bytes) { [fresh release]; return [xe_zero_ready(dev) retain]; }
    memset(bytes, 0, XE_PAT_LEN + 64);
#if defined(__x86_64__)
    // The source uses write-combined storage. Drain stores before publication.
    __asm__ volatile("sfence" ::: "memory");
#endif
    __atomic_fetch_add(&g_stat_pat_misses, 1ull, __ATOMIC_RELAXED);
    id<MTLBuffer> pinned = [fresh retain];
    os_unfair_lock_lock(&g_patm);
    XeDevBlitCache *dc = xe_dev_cache_locked(dev);
    if (dc && !dc->patZero) {
      dc->patZero = pinned;
      pinned = nil;
      __atomic_store_n(&g_zero_ready[dc-g_dev_caches], dc, __ATOMIC_RELEASE);
    }
    os_unfair_lock_unlock(&g_patm);
    [pinned release];
    return fresh;
  }

'''+s[b:]
p.write_text(s)
Path('证据/zero.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True))))
for name,txt in [('base',old),('zero',s)]:
 # Compile the unchanged function bodies and state in isolation.
 Path('证据/'+name+'.inc').write_text(txt[txt.index('#define XE_PAT_LEN'):txt.index('static BOOL xe_fill_as_copy')])
a=s.index('static BOOL xe_fill_as_copy')
s=s[:a]+'''// Only this encoder-local use may borrow. Published patZero is never
// replaced, recycled or released by the library, even on device-cache overflow.
static inline id<MTLBuffer> xe_pattern_for_copy(id<MTLDevice> dev, uint32_t value, NSUInteger len, BOOL defer, BOOL* recycle, BOOL* borrowed) {
  *borrowed = NO;
  if (value == 0 && dev) {
    id<MTLBuffer> ready = xe_zero_ready(dev);
    if (ready) {
      *borrowed = YES;
      *recycle = NO;
      __atomic_fetch_add(&g_stat_pat_hits, 1ull, __ATOMIC_RELAXED);
      return ready;
    }
  }
  return xe_pattern_acquire(dev, value, len, defer, recycle);
}
'''+s[a:]
s=s.replace('id<MTLBuffer> p = xe_pattern_acquire(dev, pat4, r.length, cb != nil, &recycleOnComplete);','BOOL borrowed = NO;\n  id<MTLBuffer> p = xe_pattern_for_copy(dev, pat4, r.length, cb != nil, &recycleOnComplete, &borrowed);')
a=s.index('static BOOL xe_fill_as_copy')
b=s.index('static void w_fill(',a)
assert s[a:b].count('[p release];')==1
s=s[:a]+s[a:b].replace('[p release];','if (!borrowed) [p release];')+s[b:]
p.write_text(s)
Path('证据/zero.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True))))
Path('证据/zero.inc').write_text(s[s.index('#define XE_PAT_LEN'):s.index('static BOOL xe_fill_as_copy')])
for name,txt in [('base',old),('zero',s)]:
 Path('证据/'+name+'.fill').write_text(txt[txt.index('static BOOL xe_fill_as_copy'):txt.index('static void w_fill(')])
