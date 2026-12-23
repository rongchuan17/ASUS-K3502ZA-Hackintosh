static long g_mip_n; static int g_mip_off;
static const void* kXeMipQ = &kXeMipQ;
static os_unfair_lock g_mipm = OS_UNFAIR_LOCK_INIT;
// Hot reads rely on the atomic, immutable association. Only the private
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
// Propagate local staging failures only to the owning synchronous copy.
typedef struct { id texture; BOOL failed; } XeMipCopy;
static __thread XeMipCopy *xe_mip_owner;
static inline void xe_mip_failed(id texture) {
  if (xe_mip_owner && xe_mip_owner->texture == texture) xe_mip_owner->failed = YES;
}
static inline BOOL nc_mip(MTLTextureDescriptor* d) {
  return !g_mip_off && d.mipmapLevelCount > 1 && d.textureType == MTLTextureType2D && d.arrayLength == 1 && d.sampleCount == 1;
}
static id nc_copia_mip(id dev, void* ptr, MTLTextureDescriptor* d, NSUInteger off, NSUInteger bpr) {
  MTLTextureDescriptor* c = [d copy]; c.storageMode = MTLStorageModeManaged;
  c.usage = c.usage | MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;
  id<MTLTexture> t = [dev newTextureWithDescriptor:c];
  [c release];
  if (!t) return nil;
  [t replaceRegion:MTLRegionMake2D(0, 0, d.width, d.height) mipmapLevel:0 withBytes:(uint8_t*)ptr + off bytesPerRow:bpr];
  id<MTLCommandQueue> q = xe_mip_queue(dev);
  id<MTLCommandBuffer> cb = [q commandBuffer];
  id<MTLBlitCommandEncoder> e = [cb blitCommandEncoder];
  if (!cb || !e) { [t release]; return nil; }
  XeMipCopy owner = { t, NO };
  XeMipCopy *previous = xe_mip_owner;
  xe_mip_owner = &owner;
  @try { [e generateMipmapsForTexture:t]; }
  @finally { xe_mip_owner = previous; }
  [e endEncoding]; [cb commit]; [cb waitUntilCompleted];
  // Do not publish a partially generated texture. Both callers already
  // have a native fallback retaining original no-copy ownership semantics.
  if (owner.failed || cb.status != MTLCommandBufferStatusCompleted || cb.error != nil) {
    [t release];
    return nil;
  }
  long n = __sync_add_and_fetch(&g_mip_n, 1);
  if (__builtin_expect(g_xe_verbose, 0) && (n <= 4 || (n & (n - 1)) == 0))
    LOG("MIP textura %lux%lu fmt=%lu níveis=%lu off=0x%lx -> cópia com mipmaps gerados (n=%ld, cb=%ld)",
        (unsigned long)d.width, (unsigned long)d.height, (unsigned long)d.pixelFormat, (unsigned long)d.mipmapLevelCount,
        (unsigned long)off, n, (long)cb.status);
  return t;
}
