from pathlib import Path
p=Path('候选/source/libxedrv_v24.m')
s=next(Path('..').glob('07-*/20261213-v9av*/userland-libxedrv-v24/source/libxedrv_v24.m')).read_text()
s=s.replace('v24-mipfix carregada','v25-mipqueue carregada').replace('// libxedrv v24 (derived from v23)','// libxedrv v25 (derived from v24)')
a=s.index('  os_unfair_lock_lock(&g_mipm);')
b=s.index('  id<MTLCommandBuffer> cb =',a)
s=s[:a]+'''  id<MTLCommandQueue> q = xe_mip_queue(dev);
'''+s[b:]
a=s.index('static inline BOOL nc_mip(')
s=s[:a]+'''// Hot reads rely on the atomic, immutable association. Only the private
// per-device gate is installed under the global lock, never a Metal queue.
static const void *kXeMipGate = &kXeMipGate;
static id<MTLCommandQueue> xe_mip_queue(id dev) {
  if (!dev) return nil;
  id<MTLCommandQueue> q = objc_getAssociatedObject(dev, kXeMipQ);
  if (q) return q;
  id gate = objc_getAssociatedObject(dev, kXeMipGate);
  if (!gate) {
    id fresh = [NSObject new];
    if (!fresh) return nil;
    os_unfair_lock_lock(&g_mipm);
    gate = objc_getAssociatedObject(dev, kXeMipGate);
    if (!gate) {
      objc_setAssociatedObject(dev, kXeMipGate, fresh, OBJC_ASSOCIATION_RETAIN);
      gate = fresh;
    }
    os_unfair_lock_unlock(&g_mipm);
    [fresh release];
  }
  @synchronized(gate) {
    q = objc_getAssociatedObject(dev, kXeMipQ);
    if (!q) {
      q = [dev newCommandQueue];
      if (q) {
        objc_setAssociatedObject(dev, kXeMipQ, q, OBJC_ASSOCIATION_RETAIN);
        [q release];
      }
    }
  }
  return q;
}
'''+s[a:]
s=s.replace('  long n = __sync_add_and_fetch(&g_mip_n, 1);','''  // Do not publish a partially generated texture. Both callers already
  // have a native fallback retaining original no-copy ownership semantics.
  if (cb.status != MTLCommandBufferStatusCompleted || cb.error != nil) {
    [t release];
    return nil;
  }
  long n = __sync_add_and_fetch(&g_mip_n, 1);''')
p.write_text(s)
s=p.read_text().replace('static inline BOOL nc_mip(','''// Propagate local staging failures only to the owning synchronous copy.
typedef struct { id texture; BOOL failed; } XeMipCopy;
static __thread XeMipCopy *xe_mip_owner;
static inline void xe_mip_failed(id texture) {
  if (xe_mip_owner && xe_mip_owner->texture == texture) xe_mip_owner->failed = YES;
}
static inline BOOL nc_mip(''')
s=s.replace('  [e generateMipmapsForTexture:t]; [e endEncoding]; [cb commit]; [cb waitUntilCompleted];','''  XeMipCopy owner = { t, NO };
  XeMipCopy *previous = xe_mip_owner;
  xe_mip_owner = &owner;
  @try { [e generateMipmapsForTexture:t]; }
  @finally { xe_mip_owner = previous; }
  [e endEncoding]; [cb commit]; [cb waitUntilCompleted];''').replace('if (cb.status != MTLCommandBufferStatusCompleted','if (owner.failed || cb.status != MTLCommandBufferStatusCompleted')
a=s.index('  if (w != 3) {',s.index('static void w_gen_mip('))
b=s.index('static void install_mipfix(',a)
key='__atomic_fetch_add(&g_stat_mipfix_fallbacks, 1ull, __ATOMIC_RELAXED);'
assert s[a:b].count(key)==6
s=s[:a]+s[a:b].replace(key,'xe_mip_failed(tex); '+key)+s[b:]
p.write_text(s)
