from pathlib import Path
p=Path('候选/metal-v431/source/v9depthfix.m')
s=Path('复测/metal-v431/source/v9depthfix.m').read_text()
needle='static id new_tex(id self,SEL cmd,id desc) {'
s=s.replace(needle,'''// An allocation descriptor cannot tell us if a texture will ever be the
// destination of a resolve. Keep this compatibility path process opt-in.
// Only device-owned private 2D color surfaces qualify. Caller heaps, views,
// untracked resources and shader-write allocations retain their own policy.
static bool v9_resolve_heap_enabled(void) {
    static dispatch_once_t once;
    static bool enabled;
    dispatch_once(&once, ^{
        const char *v=getenv("V9MTL_RESOLVE_HEAP");
        enabled=v && !strcmp(v,"1");
    });
    return enabled;
}
static id v9_color_target(id<MTLDevice> dev,MTLTextureDescriptor *td) {
    if(!v9_resolve_heap_enabled() || !td) return nil;
    MTLPixelFormat fmt=td.pixelFormat;
    if((fmt!=MTLPixelFormatRGBA8Unorm && fmt!=MTLPixelFormatBGRA8Unorm) ||
       td.storageMode!=MTLStorageModePrivate || td.textureType!=MTLTextureType2D ||
       td.sampleCount!=1 || td.mipmapLevelCount!=1 || td.arrayLength!=1 || td.depth!=1 ||
       !td.width || !td.height || td.hazardTrackingMode==MTLHazardTrackingModeUntracked ||
       td.cpuCacheMode!=MTLCPUCacheModeDefaultCache || !td.allowGPUOptimizedContents ||
       (td.usage!=MTLTextureUsageRenderTarget &&
        td.usage!=(MTLTextureUsageRenderTarget|MTLTextureUsageShaderRead)) ||
       !__atomic_load_n(&g_depth_installed,__ATOMIC_ACQUIRE) || disabled()) return nil;
    MTLSizeAndAlign sa=[dev heapTextureSizeAndAlignWithDescriptor:td];
    if(!sa.size || !sa.align) return nil;
    MTLHeapDescriptor *hd=[MTLHeapDescriptor new];
    hd.storageMode=MTLStorageModePrivate;
    hd.hazardTrackingMode=MTLHazardTrackingModeTracked;
    hd.size=sa.size;
    id<MTLHeap> heap=nil;
    @try {
        heap=[dev newHeapWithDescriptor:hd];
        return [heap newTextureWithDescriptor:td];
    } @finally {
        [heap release];
        [hd release];
    }
}
'''+needle)
s=s.replace('    MTLTextureDescriptor *td=desc;', '''    MTLTextureDescriptor *td=desc;
    id color=v9_color_target(self,td);
    if(color)return color; // +1 from newTexture. On nil use original allocation.''')
p.write_text(s)
