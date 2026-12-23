from pathlib import Path
p=Path('候选/source/libxedrv_v24.m')
s=next(Path('..').glob('68-*/候选/source/libxedrv_v24.m')).read_text()
s=s.replace('libxedrv v25 (derived from v24)','libxedrv v26 (derived from v25)').replace('v25-mipqueue','v26-slice')
a=s.index('static void w_gen_mip(')
s=s[:a]+'''// Per-call scratch only. No sharing between encoders, queues or in-flight calls.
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
  d.usage = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;
  id<MTLTexture> scratch = [dev newTextureWithDescriptor:d];
  if (!scratch) {
    d.usage = MTLTextureUsageShaderRead;
    scratch = [dev newTextureWithDescriptor:d];
  }
  [d release];
  return scratch;
}
'''+s[a:]
a=s.index('  if (w != 3) {',s.index('static void w_gen_mip('))
b=s.index('static void install_mipfix(',a)
s=s[:a]+'''  // Reserve the full working set before writing any slice. Each blit below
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
'''+s[b:]
p.write_text(s)
