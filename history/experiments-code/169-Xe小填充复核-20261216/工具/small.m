// 16 immutable byte patterns per page group. Every region has a 64-byte
// guard so the Xe 3D-copy alignment workaround stays inside its region.
enum { XE_BYTE_DATA=4096, XE_BYTE_STRIDE=4160, XE_BYTE_GROUP=16 };
static id<MTLBuffer> xe_byte_source(id<MTLDevice> dev, unsigned value) {
  if (!dev || value>255) return nil;
  static __thread XeDevBlitCache *last;
  XeDevBlitCache *cache=last;
  if (!cache || cache->dev!=(void*)dev) {
    os_unfair_lock_lock(&g_patm);
    cache=xe_dev_cache_locked(dev);
    os_unfair_lock_unlock(&g_patm);
    if(!cache)return nil;
    last=cache;
  }
  // Cache slots never move and published groups are never evicted.
  unsigned group=value/XE_BYTE_GROUP;
  void **slot=&cache->bytes[group];
  void *ready=__atomic_load_n(slot,__ATOMIC_ACQUIRE);
  if (ready) { __atomic_fetch_add(&g_stat_pat_hits,1ull,__ATOMIC_RELAXED); return (id<MTLBuffer>)ready; }
  id<MTLBuffer> fresh=[dev newBufferWithLength:XE_BYTE_GROUP*XE_BYTE_STRIDE
      options:MTLResourceStorageModeShared|MTLResourceCPUCacheModeWriteCombined];
  if(!fresh)return nil;
  uint8_t *p=fresh.contents;
  if(!p){[fresh release];return nil;}
  for(unsigned i=0;i<XE_BYTE_GROUP;i++)
    memset(p+i*XE_BYTE_STRIDE,group*XE_BYTE_GROUP+i,XE_BYTE_STRIDE);
  __atomic_fetch_add(&g_stat_pat_misses,1ull,__ATOMIC_RELAXED);
  if(__atomic_compare_exchange_n(slot,&ready,(void*)fresh,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))
    return fresh;
  [fresh release];
  return (id<MTLBuffer>)ready;
}
