/* K3502ZA Clear compatibility (P1-C), embedded in v9mtlinitfix v4.11.
 * Fixes hardware edge-pixel corruption on single-sample non-integer color attachments
 * cleared via MTLLoadActionClear + store when both width and height at the target
 * mip level are not multiples of 8: ((mw & 7) != 0 && (mh & 7) != 0).
 * Replaces only those affected clear attachments with an isolated fullscreen-triangle
 * render pre-pass on the same command buffer, preserving clearColor, format/sRGB,
 * level/slice/depthPlane, depth/stencil attachments, and multi-attachment passes.
 * Standard 8-aligned resolutions (1280x720, 1440x810, 1920x1080, 2560x1440, 2880x1620,
 * 3840x2160, 64x64, 256x256, 512x512) take the zero-overhead fast path.
 */
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/message.h>
#import <os/lock.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define V9CLEARFIX_MAX_PSOS 64

typedef struct {
    void *device;
    NSUInteger pixelFormat;
    void *pso; // +1 retained id<MTLRenderPipelineState>
} V9ClearFixPsoEntry;

static os_unfair_lock g_clearfix_lock = OS_UNFAIR_LOCK_INIT;
static V9ClearFixPsoEntry g_clearfix_psos[V9CLEARFIX_MAX_PSOS];
static uint64_t g_stat_clearfix_passes = 0;
static uint64_t g_stat_clearfix_atts = 0;
static uint64_t g_stat_clearfix_fallbacks = 0;

static const char *kV9ClearFixShaderSrc =
    "#include <metal_stdlib>\n"
    "using namespace metal;\n"
    "vertex float4 v9cf_vert(uint vid [[vertex_id]]) {\n"
    "    float2 pos = float2((vid == 1) ? 3.0f : -1.0f, (vid == 2) ? 3.0f : -1.0f);\n"
    "    return float4(pos, 0.0f, 1.0f);\n"
    "}\n"
    "fragment float4 v9cf_frag(constant float4 &col [[buffer(0)]]) {\n"
    "    return col;\n"
    "}\n";

static inline bool v9clearfix_disabled(void) {
#ifdef V9CLEARFIX_FAST_DISABLED
    return V9CLEARFIX_FAST_DISABLED();
#else
#ifdef V9CLEARFIX_PARENT_DISABLED
    if (V9CLEARFIX_PARENT_DISABLED()) return true;
#endif
    return getenv("V9CLEARFIX_DISABLE") != NULL ||
           access("/tmp/v9clearfix-disable", F_OK) == 0 ||
           access("/Library/GPUBundles/v9clearfix-disable", F_OK) == 0;
#endif
}

static inline bool v9clearfix_supported_format(MTLPixelFormat fmt) {
    switch (fmt) {
        case MTLPixelFormatA8Unorm:
        case MTLPixelFormatR8Unorm:
        case MTLPixelFormatR8Unorm_sRGB:
        case MTLPixelFormatRG8Unorm:
        case MTLPixelFormatRG8Unorm_sRGB:
        case MTLPixelFormatRGBA8Unorm:
        case MTLPixelFormatRGBA8Unorm_sRGB:
        case MTLPixelFormatBGRA8Unorm:
        case MTLPixelFormatBGRA8Unorm_sRGB:
        case MTLPixelFormatRGB10A2Unorm:
        case MTLPixelFormatBGR10A2Unorm:
        case MTLPixelFormatRG11B10Float:
        case MTLPixelFormatR16Float:
        case MTLPixelFormatRG16Float:
        case MTLPixelFormatRGBA16Float:
        case MTLPixelFormatR32Float:
        case MTLPixelFormatRG32Float:
        case MTLPixelFormatRGBA32Float:
        case MTLPixelFormatBGR10_XR:
        case MTLPixelFormatBGR10_XR_sRGB:
        case MTLPixelFormatBGRA10_XR:
        case MTLPixelFormatBGRA10_XR_sRGB:
            return true;
        default:
            return false;
    }
}

static inline bool v9clearfix_needs_att_with_tex(MTLRenderPassColorAttachmentDescriptor *att, id<MTLTexture> tex, NSUInteger *outW, NSUInteger *outH) {
    if (!att || !tex || att.loadAction != MTLLoadActionClear) return false;
    NSUInteger lv = att.level;
    if (__builtin_expect(lv >= 64, 0)) return false;
    NSUInteger mw = tex.width >> lv; if (mw == 0) mw = 1;
    if (__builtin_expect((mw & 7u) == 0, 1)) return false;
    NSUInteger mh = tex.height >> lv; if (mh == 0) mh = 1;
    if (__builtin_expect((mh & 7u) == 0, 1)) return false;
    if (tex.sampleCount != 1) return false;
    MTLTextureType tt = tex.textureType;
    if (tt != MTLTextureType2D && tt != MTLTextureType2DArray &&
        tt != MTLTextureTypeCube && tt != MTLTextureTypeCubeArray && tt != MTLTextureType3D) {
        return false;
    }
    if (!v9clearfix_supported_format(tex.pixelFormat)) return false;
    if (outW) *outW = mw;
    if (outH) *outH = mh;
    return true;
}

static inline bool v9clearfix_needs_att(MTLRenderPassColorAttachmentDescriptor *att, NSUInteger *outW, NSUInteger *outH) {
    if (!att || att.loadAction != MTLLoadActionClear || att.storeAction == MTLStoreActionDontCare) return false;
    id<MTLTexture> tex = att.texture;
    if (!tex) return false;
    return v9clearfix_needs_att_with_tex(att, tex, outW, outH);
}

static id<MTLRenderPipelineState> v9clearfix_get_pso(id<MTLDevice> dev, MTLPixelFormat fmt) {
    if (!dev) return nil;
    void *dptr = (void *)dev;
    os_unfair_lock_lock(&g_clearfix_lock);
    for (int i = 0; i < V9CLEARFIX_MAX_PSOS; i++) {
        if (g_clearfix_psos[i].device == dptr && g_clearfix_psos[i].pixelFormat == (NSUInteger)fmt && g_clearfix_psos[i].pso) {
            id<MTLRenderPipelineState> p = (id<MTLRenderPipelineState>)g_clearfix_psos[i].pso;
            os_unfair_lock_unlock(&g_clearfix_lock);
            return p;
        }
    }
    os_unfair_lock_unlock(&g_clearfix_lock);

    id<MTLRenderPipelineState> newPso = nil;
    @autoreleasepool {
        NSError *err = nil;
        NSString *src = [NSString stringWithUTF8String:kV9ClearFixShaderSrc];
        id<MTLLibrary> lib = [dev newLibraryWithSource:src options:nil error:&err];
        if (lib) {
            id<MTLFunction> vf = [lib newFunctionWithName:@"v9cf_vert"];
            id<MTLFunction> ff = [lib newFunctionWithName:@"v9cf_frag"];
            if (vf && ff) {
                MTLRenderPipelineDescriptor *pd = [MTLRenderPipelineDescriptor new];
                pd.vertexFunction = vf;
                pd.fragmentFunction = ff;
                pd.colorAttachments[0].pixelFormat = fmt;
                pd.colorAttachments[0].blendingEnabled = NO;
                pd.colorAttachments[0].writeMask = MTLColorWriteMaskAll;
                newPso = [dev newRenderPipelineStateWithDescriptor:pd error:&err];
                [pd release];
            }
            [vf release];
            [ff release];
            [lib release];
        }
    }
    if (!newPso) return nil;

    os_unfair_lock_lock(&g_clearfix_lock);
    int freeIdx = -1;
    for (int i = 0; i < V9CLEARFIX_MAX_PSOS; i++) {
        if (g_clearfix_psos[i].device == dptr && g_clearfix_psos[i].pixelFormat == (NSUInteger)fmt && g_clearfix_psos[i].pso) {
            id<MTLRenderPipelineState> existing = (id<MTLRenderPipelineState>)g_clearfix_psos[i].pso;
            os_unfair_lock_unlock(&g_clearfix_lock);
            [newPso release];
            return existing;
        }
        if (freeIdx < 0 && g_clearfix_psos[i].device == NULL) freeIdx = i;
    }
    if (freeIdx >= 0) {
        g_clearfix_psos[freeIdx].device = dptr;
        g_clearfix_psos[freeIdx].pixelFormat = (NSUInteger)fmt;
        g_clearfix_psos[freeIdx].pso = (void *)newPso; // +1 retained for process lifetime
        os_unfair_lock_unlock(&g_clearfix_lock);
        return newPso;
    }
    os_unfair_lock_unlock(&g_clearfix_lock);
    return [newPso autorelease];
}

static id v9clearfix_apply_fix(id cb, MTLRenderPassDescriptor *rp, Encoder1ObjIMP origRender, uint8_t fixMask) {
    if (__builtin_expect(fixMask == 0 || !cb || !rp || !origRender, 1)) return rp;

    id<MTLDevice> dev = ((id (*)(id, SEL))objc_msgSend)(cb, g_sel_device);
    if (!dev) return rp;

    uint8_t fixedMask = 0;
    const int prevPreinit = t_in_preinit;
    t_in_preinit = 1;
    @try {
        @autoreleasepool {
            MTLRenderPassColorAttachmentDescriptorArray *atts = rp.colorAttachments;
            for (NSUInteger i = 0; i < 8; i++) {
                if (!(fixMask & (1u << i))) continue;
                MTLRenderPassColorAttachmentDescriptor *att = atts[i];
                id<MTLTexture> tex = att.texture;
                id<MTLRenderPipelineState> pso = v9clearfix_get_pso(dev, tex.pixelFormat);
                if (!pso) {
                    __atomic_fetch_add(&g_stat_clearfix_fallbacks, 1ull, __ATOMIC_RELAXED);
                    continue;
                }
                MTLRenderPassDescriptor *pre = [MTLRenderPassDescriptor renderPassDescriptor];
                MTLRenderPassColorAttachmentDescriptor *pa = pre.colorAttachments[0];
                pa.texture = tex;
                pa.level = att.level;
                pa.slice = att.slice;
                pa.depthPlane = att.depthPlane;
                pa.loadAction = MTLLoadActionDontCare;
                pa.storeAction = MTLStoreActionStore;
                id<MTLRenderCommandEncoder> enc = origRender(cb, g_sel_renderEncWithDesc, pre);
                if (!enc) {
                    __atomic_fetch_add(&g_stat_clearfix_fallbacks, 1ull, __ATOMIC_RELAXED);
                    continue;
                }
                MTLClearColor cc = att.clearColor;
                float rgba[4] = { (float)cc.red, (float)cc.green, (float)cc.blue, (float)cc.alpha };
                [enc setRenderPipelineState:pso];
                [enc setFragmentBytes:rgba length:sizeof(rgba) atIndex:0];
                [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                [enc endEncoding];
                fixedMask |= (uint8_t)(1u << i);
                __atomic_fetch_add(&g_stat_clearfix_atts, 1ull, __ATOMIC_RELAXED);
            }
        }
    } @finally {
        t_in_preinit = prevPreinit;
    }

    if (fixedMask == 0) return rp;
    __atomic_fetch_add(&g_stat_clearfix_passes, 1ull, __ATOMIC_RELAXED);
    MTLRenderPassDescriptor *mainDesc = [[rp copy] autorelease];
    MTLRenderPassColorAttachmentDescriptorArray *matts = mainDesc.colorAttachments;
    for (NSUInteger i = 0; i < 8; i++) {
        if (fixedMask & (1u << i)) {
            matts[i].loadAction = MTLLoadActionLoad;
        }
    }
    return mainDesc;
}

static id __attribute__((unused)) v9clearfix_prepare_render(id cb, id descObj, Encoder1ObjIMP origRender) {
    if (__builtin_expect(!cb || !descObj || !origRender || v9clearfix_disabled(), 0)) return descObj;
    MTLRenderPassDescriptor *rp = (MTLRenderPassDescriptor *)descObj;
    if (rp.renderTargetArrayLength > 1) return descObj;
    MTLRenderPassColorAttachmentDescriptorArray *atts = rp.colorAttachments;
    uint8_t fixMask = 0;
    for (NSUInteger i = 0; i < 8; i++) {
        MTLRenderPassColorAttachmentDescriptor *att = atts[i];
        if (v9clearfix_needs_att(att, NULL, NULL)) {
            fixMask |= (uint8_t)(1u << i);
        }
    }
    if (__builtin_expect(fixMask == 0, 1)) return descObj;
    return v9clearfix_apply_fix(cb, rp, origRender, fixMask);
}

__attribute__((visibility("default")))
void v9clearfix_get_stats(uint64_t *passes, uint64_t *atts, uint64_t *fallbacks) {
    if (passes)    *passes    = __atomic_load_n(&g_stat_clearfix_passes, __ATOMIC_RELAXED);
    if (atts)      *atts      = __atomic_load_n(&g_stat_clearfix_atts, __ATOMIC_RELAXED);
    if (fallbacks) *fallbacks = __atomic_load_n(&g_stat_clearfix_fallbacks, __ATOMIC_RELAXED);
}
