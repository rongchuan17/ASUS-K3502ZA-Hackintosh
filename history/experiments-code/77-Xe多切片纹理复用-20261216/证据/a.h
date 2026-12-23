static void mip_a(id s, SEL c, id<MTLTexture> tex) {
  typedef void (*GM)(id, SEL, id);
  if (__builtin_expect(g_mip_fix_off || !tex || !xe_is_igblit(s), 0)) {
    ((GM)g_gen_mip)(s, c, tex);
    return;
  }
  NSUInteger w = tex.width, h = tex.height, levels = tex.mipmapLevelCount;
  MTLTextureType ttype = tex.textureType;
  BOOL supportedType = (ttype == MTLTextureType2D || ttype == MTLTextureType2DArray ||
                        ttype == MTLTextureTypeCube || ttype == MTLTextureTypeCubeArray);
  NSUInteger slices = tex.arrayLength * ((ttype == MTLTextureTypeCube || ttype == MTLTextureTypeCubeArray) ? 6u : 1u);
  if (__builtin_expect(w > 4 || levels < 2 || (levels == 2 && slices <= 1) || tex.sampleCount != 1 || !supportedType, 1)) {
    ((GM)g_gen_mip)(s, c, tex);
    return;
  }
  id<MTLDevice> dev = tex.device;
  if (!dev || !slices || w == 0) {
    ((GM)g_gen_mip)(s, c, tex);
    __atomic_fetch_add(&g_stat_mipfix_fallbacks, 1ull, __ATOMIC_RELAXED);
    return;
  }
  id<MTLBlitCommandEncoder> enc = (id<MTLBlitCommandEncoder>)s;
  id<MTLCommandBuffer> cb = g_sel_commandBuffer ? ((id(*)(id, SEL))objc_msgSend)(s, g_sel_commandBuffer) : nil;

  if (w != 3) {
    // w in {1, 2, 4}: tile base level 0 across width 8 in a 2D staging texture per slice.
    for (NSUInteger sl = 0; sl < slices; sl++) {
      MTLTextureDescriptor* sd = [MTLTextureDescriptor new];
      if (!sd) { xe_mip_failed(tex); __atomic_fetch_add(&g_stat_mipfix_fallbacks, 1ull, __ATOMIC_RELAXED); return; }
      sd.textureType = MTLTextureType2D;
      sd.pixelFormat = tex.pixelFormat;
      sd.width = 8;
      sd.height = h;
      sd.mipmapLevelCount = levels;
      sd.arrayLength = 1;
      sd.storageMode = MTLStorageModePrivate;
      sd.usage = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;
      id<MTLTexture> staging = [dev newTextureWithDescriptor:sd];
      if (!staging) { sd.usage = MTLTextureUsageShaderRead; staging = [dev newTextureWithDescriptor:sd]; }
      [sd release];
      if (!staging) { xe_mip_failed(tex); __atomic_fetch_add(&g_stat_mipfix_fallbacks, 1ull, __ATOMIC_RELAXED); return; }

      for (NSUInteger x = 0; x < 8; x += w) {
        [enc copyFromTexture:tex sourceSlice:sl sourceLevel:0 sourceOrigin:MTLOriginMake(0, 0, 0)
                    sourceSize:MTLSizeMake(w, h, 1)
                     toTexture:staging destinationSlice:0 destinationLevel:0 destinationOrigin:MTLOriginMake(x, 0, 0)];
      }
      ((GM)g_gen_mip)(s, c, staging);
      for (NSUInteger lvl = 1; lvl < levels; lvl++) {
        NSUInteger wl = (w >> lvl) ? (w >> lvl) : 1;
        NSUInteger hl = (h >> lvl) ? (h >> lvl) : 1;
        [enc copyFromTexture:staging sourceSlice:0 sourceLevel:lvl sourceOrigin:MTLOriginMake(0, 0, 0)
                    sourceSize:MTLSizeMake(wl, hl, 1)
                     toTexture:tex destinationSlice:sl destinationLevel:lvl destinationOrigin:MTLOriginMake(0, 0, 0)];
      }
      if (cb) { [cb addCompletedHandler:^(id<MTLCommandBuffer> done) { (void)done; (void)staging; }]; }
      [staging release];
    }
    __atomic_fetch_add(&g_stat_mipfix_calls, 1ull, __ATOMIC_RELAXED);
    __atomic_fetch_add(&g_stat_mipfix_levels, (uint64_t)((levels - 1) * slices), __ATOMIC_RELAXED);
    return;
  }

  // w == 3: generate level 1 (1 x h1) on a 2D texture (safe on hardware), then tile into width-8 2D staging.
  NSUInteger h1 = (h > 1) ? (h >> 1) : 1;
  if (slices == 1) {
    ((GM)g_gen_mip)(s, c, tex);
  }
  for (NSUInteger sl = 0; sl < slices; sl++) {
    id<MTLTexture> lv1Src = tex;
    NSUInteger lv1SrcSlice = sl;
    id<MTLTexture> tmp1 = nil;
    if (slices > 1) {
      MTLTextureDescriptor* d1 = [MTLTextureDescriptor new];
      if (!d1) { xe_mip_failed(tex); __atomic_fetch_add(&g_stat_mipfix_fallbacks, 1ull, __ATOMIC_RELAXED); return; }
      d1.textureType = MTLTextureType2D;
      d1.pixelFormat = tex.pixelFormat;
      d1.width = 3;
      d1.height = h;
      d1.mipmapLevelCount = 2;
      d1.arrayLength = 1;
      d1.storageMode = MTLStorageModePrivate;
      d1.usage = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;
      tmp1 = [dev newTextureWithDescriptor:d1];
      if (!tmp1) { d1.usage = MTLTextureUsageShaderRead; tmp1 = [dev newTextureWithDescriptor:d1]; }
      [d1 release];
      if (!tmp1) { xe_mip_failed(tex); __atomic_fetch_add(&g_stat_mipfix_fallbacks, 1ull, __ATOMIC_RELAXED); return; }
      [enc copyFromTexture:tex sourceSlice:sl sourceLevel:0 sourceOrigin:MTLOriginMake(0, 0, 0)
                  sourceSize:MTLSizeMake(3, h, 1)
                   toTexture:tmp1 destinationSlice:0 destinationLevel:0 destinationOrigin:MTLOriginMake(0, 0, 0)];
      ((GM)g_gen_mip)(s, c, tmp1);
      [enc copyFromTexture:tmp1 sourceSlice:0 sourceLevel:1 sourceOrigin:MTLOriginMake(0, 0, 0)
                  sourceSize:MTLSizeMake(1, h1, 1)
                   toTexture:tex destinationSlice:sl destinationLevel:1 destinationOrigin:MTLOriginMake(0, 0, 0)];
      lv1Src = tmp1;
      lv1SrcSlice = 0;
    }
    if (levels > 2) {
      MTLTextureDescriptor* sd = [MTLTextureDescriptor new];
      if (!sd) {
        if (tmp1) { if (cb) [cb addCompletedHandler:^(id<MTLCommandBuffer> done){(void)done;(void)tmp1;}]; [tmp1 release]; }
        xe_mip_failed(tex); __atomic_fetch_add(&g_stat_mipfix_fallbacks, 1ull, __ATOMIC_RELAXED);
        return;
      }
      sd.textureType = MTLTextureType2D;
      sd.pixelFormat = tex.pixelFormat;
      sd.width = 8;
      sd.height = h1;
      sd.mipmapLevelCount = levels - 1;
      sd.arrayLength = 1;
      sd.storageMode = MTLStorageModePrivate;
      sd.usage = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;
      id<MTLTexture> staging = [dev newTextureWithDescriptor:sd];
      if (!staging) { sd.usage = MTLTextureUsageShaderRead; staging = [dev newTextureWithDescriptor:sd]; }
      [sd release];
      if (!staging) {
        if (tmp1) { if (cb) [cb addCompletedHandler:^(id<MTLCommandBuffer> done){(void)done;(void)tmp1;}]; [tmp1 release]; }
        xe_mip_failed(tex); __atomic_fetch_add(&g_stat_mipfix_fallbacks, 1ull, __ATOMIC_RELAXED);
        return;
      }
      for (NSUInteger x = 0; x < 8; x++) {
        [enc copyFromTexture:lv1Src sourceSlice:lv1SrcSlice sourceLevel:1 sourceOrigin:MTLOriginMake(0, 0, 0)
                    sourceSize:MTLSizeMake(1, h1, 1)
                     toTexture:staging destinationSlice:0 destinationLevel:0 destinationOrigin:MTLOriginMake(x, 0, 0)];
      }
      ((GM)g_gen_mip)(s, c, staging);
      for (NSUInteger lvl = 2; lvl < levels; lvl++) {
        NSUInteger wl = (w >> lvl) ? (w >> lvl) : 1;
        NSUInteger hl = (h >> lvl) ? (h >> lvl) : 1;
        [enc copyFromTexture:staging sourceSlice:0 sourceLevel:(lvl - 1) sourceOrigin:MTLOriginMake(0, 0, 0)
                    sourceSize:MTLSizeMake(wl, hl, 1)
                     toTexture:tex destinationSlice:sl destinationLevel:lvl destinationOrigin:MTLOriginMake(0, 0, 0)];
      }
      if (cb) { [cb addCompletedHandler:^(id<MTLCommandBuffer> done) { (void)done; (void)staging; }]; }
      [staging release];
    }
    if (tmp1) {
      if (cb) { [cb addCompletedHandler:^(id<MTLCommandBuffer> done) { (void)done; (void)tmp1; }]; }
      [tmp1 release];
    }
  }
  __atomic_fetch_add(&g_stat_mipfix_calls, 1ull, __ATOMIC_RELAXED);
  __atomic_fetch_add(&g_stat_mipfix_levels, (uint64_t)((levels > 2 ? (levels - 2) : 1) * slices), __ATOMIC_RELAXED);
}
