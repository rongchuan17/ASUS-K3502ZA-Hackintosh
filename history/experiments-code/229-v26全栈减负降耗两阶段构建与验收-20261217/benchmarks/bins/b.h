static id<MTLTexture> xe_new_mip_scratch(id<MTLDevice> dev, MTLPixelFormat fmt,
                                        NSUInteger w, NSUInteger h, NSUInteger levels) {
  MTLTextureDescriptor *d = [MTLTextureDescriptor new];
  if (!d) return nil;
  d.textureType = MTLTextureType2D;
  d.pixelFormat = fmt;
  d.width = w;
  d.height = h;
  d.mipmapLevelCount = levels;
  d.arrayLength = 1;
  d.storageMode = MTLStorageModePrivate;
  d.allowGPUOptimizedContents = NO;
  d.usage = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;
  id<MTLTexture> scratch = [dev newTextureWithDescriptor:d];
  if (!scratch) {
    d.usage = MTLTextureUsageShaderRead;
    scratch = [dev newTextureWithDescriptor:d];
  }
  [d release];
  return scratch;
}
static void mip_b(id s, SEL c, id<MTLTexture> tex) {
  typedef void (*GM)(id, SEL, id);
  if (__builtin_expect(g_mip_fix_off || !tex || !xe_is_igblit(s), 0)) {
    ((GM)g_gen_mip)(s, c, tex);
    return;
  }
  NSUInteger w = tex.width;
  if (__builtin_expect(w > 4, 1)) {
    ((GM)g_gen_mip)(s, c, tex);
    return;
  }
  NSUInteger h = tex.height, levels = tex.mipmapLevelCount;
  MTLTextureType ttype = tex.textureType;
  BOOL supportedType = (ttype == MTLTextureType2D || ttype == MTLTextureType2DArray ||
                        ttype == MTLTextureTypeCube || ttype == MTLTextureTypeCubeArray);
  NSUInteger slices = tex.arrayLength * ((ttype == MTLTextureTypeCube || ttype == MTLTextureTypeCubeArray) ? 6u : 1u);
  if (__builtin_expect(levels < 2 || (levels == 2 && slices <= 1) || tex.sampleCount != 1 || !supportedType, 1)) {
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

  // Reserve the full working set before writing any slice. Each blit below
  // consumes its source before the same tracked scratch is overwritten.
  BOOL odd = w == 3;
  BOOL needFirst = odd && slices > 1;
  BOOL needTile = !odd || levels > 2;
  NSUInteger tileHeight = odd ? MAX(h >> 1, 1u) : h;
  NSUInteger base = odd ? 1 : 0;
  id<MTLTexture> tmp1 = needFirst ? xe_new_mip_scratch(dev, tex.pixelFormat, 3, h, 2) : nil;
  id<MTLTexture> staging = nil;
  if (needFirst && !tmp1) goto failed;
  if (needTile) {
    staging = xe_new_mip_scratch(dev, tex.pixelFormat, 8, tileHeight, levels - base);
    if (!staging) goto failed;
  }
  if (odd && !needFirst) ((GM)g_gen_mip)(s, c, tex);
  for (NSUInteger sl = 0; sl < slices; ++sl) {
    if (needFirst) {
      [enc copyFromTexture:tex sourceSlice:sl sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0)
                sourceSize:MTLSizeMake(3,h,1)
                 toTexture:tmp1 destinationSlice:0 destinationLevel:0 destinationOrigin:MTLOriginMake(0,0,0)];
      ((GM)g_gen_mip)(s, c, tmp1);
      [enc copyFromTexture:tmp1 sourceSlice:0 sourceLevel:1 sourceOrigin:MTLOriginMake(0,0,0)
                sourceSize:MTLSizeMake(1,tileHeight,1)
                 toTexture:tex destinationSlice:sl destinationLevel:1 destinationOrigin:MTLOriginMake(0,0,0)];
    }
    if (!needTile) continue;
    NSUInteger step = odd ? 1 : w;
    for (NSUInteger x = 0; x < 8; x += step) {
      [enc copyFromTexture:(tmp1 ?: tex) sourceSlice:(tmp1 ? 0 : sl) sourceLevel:base sourceOrigin:MTLOriginMake(0,0,0)
                sourceSize:MTLSizeMake(step,tileHeight,1)
                 toTexture:staging destinationSlice:0 destinationLevel:0 destinationOrigin:MTLOriginMake(x,0,0)];
    }
    ((GM)g_gen_mip)(s, c, staging);
    for (NSUInteger lvl = base + 1; lvl < levels; ++lvl) {
      [enc copyFromTexture:staging sourceSlice:0 sourceLevel:(lvl-base) sourceOrigin:MTLOriginMake(0,0,0)
                sourceSize:MTLSizeMake(MAX(w >> lvl,1u),MAX(h >> lvl,1u),1)
                 toTexture:tex destinationSlice:sl destinationLevel:lvl destinationOrigin:MTLOriginMake(0,0,0)];
    }
  }
  if (cb) [cb addCompletedHandler:^(id<MTLCommandBuffer> done) {
    (void)done; (void)tmp1; (void)staging;
  }];
  [tmp1 release];
  [staging release];
  __atomic_fetch_add(&g_stat_mipfix_calls, 1ull, __ATOMIC_RELAXED);
  __atomic_fetch_add(&g_stat_mipfix_levels, (uint64_t)((odd && levels > 2 ? levels - 2 : levels - 1) * slices), __ATOMIC_RELAXED);
  return;
failed:
  [tmp1 release];
  [staging release];
  xe_mip_failed(tex);
  __atomic_fetch_add(&g_stat_mipfix_fallbacks, 1ull, __ATOMIC_RELAXED);
}
