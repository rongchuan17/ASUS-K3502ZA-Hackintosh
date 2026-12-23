// libxedrv v29-v26-computefix (derived from v28-v26: adds xe_compute_fix.h fixing Gen12 IGC addc/subb non-zero
// dst subregister carry corruption + serial compute disp #0 missing post-walker PIPE_CONTROL & Gen12 HDC flush;
// preserves 100% of v28-v26 blit/mipfix/nocomp/pd_wrapper/ASUS-GVA-v3 behavior).
// libxedrv v28-v26 (derived from v27m-v25: exact IGBL::shouldUse2DBlit 128 KiB + 64 MiB wrap + heap gpuAddress 64B alignment predicate in w_b2b,
// retires dead Tier 1/2 VRAM pools, 64B cache-line alignment eliminating g_zero_ready/g_patm false sharing, pthread_key TLS destructor for pd_wrapper,
// unrolled misc_to_old, race-free async pipeline logger, allowGPUOptimizedContents=NO in internal staging, 1-send w_gen_mip fast-reject).
// v24 additions:
//  - Exports xedrv_depth_compat_abi_version() == 1 for explicit pairing with libv9mtlinitfix v4.11+ v9depthfix.
//  - Fixes P2-G1 narrow-texture (width <= 4, levels > 2) generateMipmapsForTexture: stale mip levels >= 2
//    via same-encoder width-8 staging mipmap generation (zero overhead fast path for width > 4).
//  - Supports synchronous MTLIOAccelDevice init hook when loaded via DYLD_INSERT_LIBRARIES for isolated testing.
// Preserves 100% of v20 ABI/rendering fixes & ASUS-GVA v3 detachment policy with zero semantic changes:
//  - Fast Mach-O __TEXT address bounds check replaces dyld-locked dladdr() in from_driver().
//  - Zero-copy / immediate-release sem_compressao_owned() skips [d copy] when allowGPUOptimizedContents==NO
//    and avoids autoreleasepool buildup when copying.
//  - Success-path verbose stats (TEX ok / PIPE ok / NOCOPY / FILL / COPIA / STENCIL64K ok) gated behind XE_LOG=1;
//    ALL failures (NIL / FALHOU / CRASH / ASUS-GVA v3 / WindowServer init) remain unconditionally logged.
//  - Cached env flags (XE_NOWIDEPITCH, XE_STENCIL_NATIVO, XE_MIP_NATIVO), SEL/Class lookups, and os_unfair_lock.
// Mudanças em relação à v7 (xe/build/llvm-bridge/xedrv.m), comparando com o adaptador do IntelIGPU-Tahoe (25G83) e com o layout medido:
//  1. _descriptorPrivate: o deslocamento de 0x10 começa em 0xa8 (o driver antigo também tem shaderValidation em 0xa0; a v7 punha
//     textureWriteRoundingMode ali). Layout antigo lido da codificação de tipo do próprio driver:
//     @[8Q]QQQQcQQQQQc q (QQ)Q(If)QQ (misc) IIQ @@@@@@@@ ^v^v @ c I Q @ Q  (0x160 bytes)
//  2. instalação SÍNCRONA no constructor (a v7 usava threads com sondagem: os primeiros pipelines podiam nascer sem os adaptadores).
//  3. dynamic libraries: o Tahoe herda supportsDynamicLibraries=YES, o driver TGL não implementa -> rejeitar com erro (como o IntelIGPU-Tahoe).
//  4. preflight de layout com log (tamanho da classe, offset do ivar _private, nomes no encoding); se falhar, NÃO converte e avisa.
//  5. modo laboratório: se existir /Library/GPUBundles/xe-lab, o WindowServer não recebe MTLDevice (fica no renderizador por software)
//     e só os nossos programas de teste usam a GPU -> iterar sem reboot.
// Logs: syslog "xedrv8: ..." (log show --predicate 'eventMessage CONTAINS "xedrv8"').
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#import <objc/message.h>
#import <mach/mach.h>
#import <mach/mach_vm.h>
#import <dlfcn.h>
#import <pthread.h>
#import <syslog.h>
#import <stdint.h>
#import <string.h>
#import <unistd.h>
#import <signal.h>
#import <execinfo.h>
#import <sys/ucontext.h>
#import <stdarg.h>
#import <time.h>
#import <IOSurface/IOSurface.h>
#include <mach-o/loader.h>
#include <mach-o/dyld.h>
#include <os/lock.h>
#include <fcntl.h>

// v13 (20/10): além do syslog, grava em /tmp/xedrv-<processo>.log (o log show não funciona sem privilégio).
// v21: thread-safe log lock + gate repetitive success stats behind XE_LOG=1 (errors, crashes, and WindowServer policy always log).
static FILE* g_logf;
static os_unfair_lock g_log_lock = OS_UNFAIR_LOCK_INIT;
static volatile sig_atomic_t g_in_crash;
static int g_xe_verbose;
static int g_is_windowserver;
static void xe_log(const char* fmt, ...) __attribute__((format(printf, 1, 2)));
static void xe_log(const char* fmt, ...) {
  char b[1024]; va_list a; va_start(a, fmt); vsnprintf(b, sizeof b, fmt, a); va_end(a);
  syslog(LOG_ERR, "xedrv21: %s", b);
  if (!g_in_crash) os_unfair_lock_lock(&g_log_lock);
  if (!g_logf) {
    const char* pn = getprogname();
    char p[256]; snprintf(p, sizeof p, "/tmp/xedrv-%s.log", pn ? pn : "unknown");
    int fd = open(p, O_WRONLY | O_CREAT | O_APPEND | O_NOFOLLOW, 0600);
    if (fd >= 0) {
      g_logf = fdopen(fd, "a");
      if (g_logf) setvbuf(g_logf, NULL, _IOLBF, 0);
      else close(fd);
    }
  }
  if (g_logf) fprintf(g_logf, "%ld %s\n", (long)time(NULL), b);
  if (!g_in_crash) os_unfair_lock_unlock(&g_log_lock);
}
#define LOG(...) xe_log(__VA_ARGS__)
#define LOG_VERBOSE(...) do { if (__builtin_expect(g_xe_verbose, 0)) xe_log(__VA_ARGS__); } while (0)
#define PRIV_SZ 0x2e0
#define LAB_FLAG "/Library/GPUBundles/xe-lab"

static const void* g_drv_base;   // base do AppleIntelTGLGraphicsMTLDriver (para reconhecer chamadas vindas dele)
static uintptr_t g_drv_text_lo, g_drv_text_hi;
static int g_layout_ok;

// ---- campo de bits "misc" (union em 0xe0 no Tahoe, 0xd0 no antigo) ----
// Exact bit-for-bit unrolled equivalent of the 21-field MISC[] mapping:
//   op=0  <- np=0 (1b), op=1 <- np=2 (1b), op=2..26 <- np=4..28 (25b), op=27..33 <- np=32..38 (7b).
static inline uint64_t misc_to_old(uint64_t n) {
  return (n & 1ULL) | ((n >> 1) & 2ULL) | ((n >> 2) & 0x07fffffcULL) | ((n >> 5) & 0x3f8000000ULL);
}

static void xe_init_driver_text_bounds(const void* base, const void* anchor_addr) {
  if (!base) return;
  const struct mach_header_64* mh = (const struct mach_header_64*)base;
  if (mh->magic != MH_MAGIC_64) return;
  const uint8_t* lc_ptr = (const uint8_t*)(mh + 1);
  uintptr_t a = (uintptr_t)anchor_addr;
  for (uint32_t i = 0; i < mh->ncmds; i++) {
    const struct load_command* lc = (const struct load_command*)lc_ptr;
    if (lc->cmdsize == 0) break;
    if (lc->cmd == LC_SEGMENT_64 && lc->cmdsize >= sizeof(struct segment_command_64)) {
      const struct segment_command_64* seg = (const struct segment_command_64*)lc;
      if ((seg->initprot & VM_PROT_EXECUTE) && strcmp(seg->segname, "__TEXT") == 0 && seg->vmsize > 0) {
        uintptr_t lo = (uintptr_t)base;
        uintptr_t hi = lo + (uintptr_t)seg->vmsize;
        if (hi > lo && (!a || (a >= lo && a < hi))) {
          g_drv_text_lo = lo;
          g_drv_text_hi = hi;
          return;
        }
      }
    }
    lc_ptr += lc->cmdsize;
  }
}

static inline int from_driver(void* ra) {
  uintptr_t p = (uintptr_t)ra;
  if (__builtin_expect(g_drv_text_lo != 0, 1)) {
    return p >= g_drv_text_lo && p < g_drv_text_hi;
  }
  Dl_info di;
  return g_drv_base && dladdr(ra, &di) && di.dli_fbase == g_drv_base;
}

// ---- _descriptorPrivate: o driver recebe uma CÓPIA no layout antigo; o Metal continua vendo a estrutura real ----
#define RING 256
typedef struct {
  uint8_t* slots[RING];
  unsigned pos;
} XePdTls;
static pthread_key_t g_pd_tls_key;
static pthread_once_t g_pd_tls_once = PTHREAD_ONCE_INIT;
static __thread XePdTls* t_pd_tls;
static __thread uint64_t t_att[RING]; static __thread unsigned t_apos;
static IMP g_orig_pd, g_orig_att;

static void xe_pd_tls_dtor(void* p) {
  XePdTls* tls = (XePdTls*)p;
  if (!tls) return;
  for (unsigned i = 0; i < RING; i++) {
    if (tls->slots[i]) free(tls->slots[i]);
  }
  free(tls);
  t_pd_tls = NULL;
}
static void xe_pd_tls_key_init(void) {
  pthread_key_create(&g_pd_tls_key, xe_pd_tls_dtor);
}
static inline XePdTls* xe_pd_tls_get(void) {
  XePdTls* tls = t_pd_tls;
  if (__builtin_expect(tls != NULL, 1)) return tls;
  pthread_once(&g_pd_tls_once, xe_pd_tls_key_init);
  tls = (XePdTls*)calloc(1, sizeof(XePdTls));
  if (!tls) return NULL;
  t_pd_tls = tls;
  pthread_setspecific(g_pd_tls_key, tls);
  return tls;
}

static void* pd_wrapper(id self, SEL _cmd) {
  void* real = ((void*(*)(id, SEL))g_orig_pd)(self, _cmd);
  if (!real || !g_layout_ok || !from_driver(__builtin_return_address(0))) return real;
  XePdTls* tls = xe_pd_tls_get();
  if (__builtin_expect(!tls, 0)) return real;
  unsigned i = (tls->pos++) & (RING - 1);
  if (!tls->slots[i]) tls->slots[i] = (uint8_t*)calloc(1, 0x400);
  uint8_t* p = tls->slots[i];
  if (__builtin_expect(!p, 0)) return real;
  const uint8_t* n = (const uint8_t*)real;
  memcpy(p, n, 0xa8);                             // 0x00..0xa8 iguais (até shaderValidation inclusive)
  memcpy(p + 0xa8, n + 0xb8, 0x60);               // 0xa8..0x108 antigo <- 0xb8..0x118 novo (pula shaderValidationState/textureWriteRoundingMode)
  *(uint64_t*)(p + 0xd0) = misc_to_old(*(const uint64_t*)(n + 0xe0));
  memcpy(p + 0x108, n + 0x198, 0x20);             // vertexBuffers, fragmentBuffers, driverCompilerOptions, gpuCompilerSPIOptions
  memcpy(p + 0x128, n + 0x1c0, 0x20);             // pad0, pad1, pluginData, needsCustomBorderColorSamplers/maxVertexAmplificationCount
  memcpy(p + 0x148, n + 0x1e0, 0x18);
  if (__builtin_expect(g_xe_verbose, 0)) {
    static int logged; if (!logged) { logged = 1; LOG("_descriptorPrivate(pipeline) convertido p/ layout antigo"); }
  }
  return p;
}
static void* att_wrapper(id self, SEL _cmd) {
  void* real = ((void*(*)(id, SEL))g_orig_att)(self, _cmd);
  if (!real || !g_layout_ok || !from_driver(__builtin_return_address(0))) return real;
  uint64_t n = *(uint64_t*)real;
  MTLRenderPipelineColorAttachmentDescriptor* a = (MTLRenderPipelineColorAttachmentDescriptor*)self;
  uint64_t old = (a.blendingEnabled ? 1ULL : 0ULL) | ((uint64_t)a.rgbBlendOperation << 1) | ((uint64_t)a.alphaBlendOperation << 4) |
    ((uint64_t)a.sourceRGBBlendFactor << 7) | ((uint64_t)a.sourceAlphaBlendFactor << 12) |
    ((uint64_t)a.destinationRGBBlendFactor << 17) | ((uint64_t)a.destinationAlphaBlendFactor << 22) |
    (((uint64_t)a.writeMask & 15) << 27) | (((n >> 33) & 31) << 31) | ((uint64_t)a.pixelFormat << 36);
  unsigned i = (t_apos++) & (RING - 1);
  t_att[i] = old;
  if (__builtin_expect(g_xe_verbose, 0)) {
    static int logged; if (!logged) { logged = 1; LOG("_descriptorPrivate(attachment) convertido p/ bits antigos"); }
  }
  return &t_att[i];
}

// preflight: confere que o Metal deste sistema tem o layout que a conversão assume (mesmos testes do IntelIGPU-Tahoe + sonda dinâmica)
static int check_layout(void) {
  Class c = objc_getClass("MTLRenderPipelineDescriptorInternal"), ac = objc_getClass("MTLRenderPipelineColorAttachmentDescriptorInternal");
  Ivar p = c ? class_getInstanceVariable(c, "_private") : NULL, ap = ac ? class_getInstanceVariable(ac, "_private") : NULL;
  const char* e = p ? ivar_getTypeEncoding(p) : NULL; const char* ae = ap ? ivar_getTypeEncoding(ap) : NULL;
  LOG_VERBOSE("layout: RPDInternal size=0x%zx _private@0x%tx; attInternal size=0x%zx _private@0x%tx",
      c ? class_getInstanceSize(c) : 0, p ? ivar_getOffset(p) : -1, ac ? class_getInstanceSize(ac) : 0, ap ? ivar_getOffset(ap) : -1);
  int ok = e && strstr(e, "\"shaderValidation\"q\"shaderValidationState\"q\"textureWriteRoundingMode\"q") &&
           strstr(e, "\"alphaToCoverageEnabled\"b2\"alphaToOneEnabled\"b2") &&
           ae && strstr(ae, "\"blendingEnabled\"b2") && strstr(ae, "\"writeMask\"b5\"logicOpEnabled\"b1\"logicOp\"b4\"pixelFormat\"b22");
  if (!ok) { LOG("layout: encoding inesperado -> conversão DESLIGADA"); return 0; }
  // sonda dinâmica: rasterSampleCount em +0xb8 e vertexDescriptor em +0x110
  SEL s = sel_registerName("_descriptorPrivate");
  MTLRenderPipelineDescriptor* d = [MTLRenderPipelineDescriptor new];
  d.vertexDescriptor = [MTLVertexDescriptor vertexDescriptor]; d.rasterSampleCount = 4;
  const uint8_t* raw = ((const void*(*)(id, SEL))objc_msgSend)(d, s);
  uint64_t cnt = 0; void* vd = NULL; memcpy(&cnt, raw + 0xb8, 8); memcpy(&vd, raw + 0x110, 8);
  ok = cnt == 4 && vd == (__bridge void*)d.vertexDescriptor;
  [d release];
  if (!ok) LOG("layout: sonda sampleCount@0xb8=%llu vertexDescriptor@0x110 ERRADO -> conversão DESLIGADA", cnt);
  else LOG_VERBOSE("layout: sonda sampleCount@0xb8=%llu vertexDescriptor@0x110 ok -> conversão ligada", cnt);
  return ok;
}

// ---- lacunas de API: selectors que o Metal do Tahoe usa e o driver TGL antigo não implementa ----
typedef struct { uint8_t r, g, b, a; } XeSwz;
static IMP g_view[6], g_buf[2];
static SEL g_sel_view[6], g_sel_buf[2];
static SEL g_sel_length, g_sel_resourceOptions, g_sel_pinnedGPUAddress, g_sel_deallocator, g_sel_contents;
static uint64_t g_invalid_idx;
static BOOL idx_ok(SEL c, uint64_t idx) {
  if (__builtin_expect(idx == g_invalid_idx, 1)) return YES;
  LOG("%s com resourceIndex explícito não suportado", sel_getName(c)); return NO;
}
static id v_initFmt(id self, SEL c, id src, NSUInteger f, uint64_t idx) { if (!idx_ok(c, idx)) { [self release]; return nil; }
  return ((id(*)(id, SEL, id, NSUInteger))g_view[0])(self, g_sel_view[0], src, f); }
static id v_initRange(id self, SEL c, id src, NSUInteger f, NSUInteger t, NSRange l, NSRange s_, uint64_t idx) { if (!idx_ok(c, idx)) { [self release]; return nil; }
  return ((id(*)(id, SEL, id, NSUInteger, NSUInteger, NSRange, NSRange))g_view[1])(self, g_sel_view[1], src, f, t, l, s_); }
static id v_initSwz(id self, SEL c, id src, NSUInteger f, NSUInteger t, NSRange l, NSRange s_, XeSwz sw, uint64_t idx) { if (!idx_ok(c, idx)) { [self release]; return nil; }
  return ((id(*)(id, SEL, id, NSUInteger, NSUInteger, NSRange, NSRange, XeSwz))g_view[2])(self, g_sel_view[2], src, f, t, l, s_, sw); }
static id v_newFmt(id self, SEL c, NSUInteger f, uint64_t idx) { if (!idx_ok(c, idx)) return nil;
  return ((id(*)(id, SEL, NSUInteger))g_view[3])(self, g_sel_view[3], f); }
static id v_newRange(id self, SEL c, NSUInteger f, NSUInteger t, NSRange l, NSRange s_, uint64_t idx) { if (!idx_ok(c, idx)) return nil;
  return ((id(*)(id, SEL, NSUInteger, NSUInteger, NSRange, NSRange))g_view[4])(self, g_sel_view[4], f, t, l, s_); }
static id v_newSwz(id self, SEL c, NSUInteger f, NSUInteger t, NSRange l, NSRange s_, XeSwz sw, uint64_t idx) { if (!idx_ok(c, idx)) return nil;
  return ((id(*)(id, SEL, NSUInteger, NSUInteger, NSRange, NSRange, XeSwz))g_view[5])(self, g_sel_view[5], f, t, l, s_, sw); }
static id rej_id(id self, SEL c) { LOG("%s não implementado", sel_getName(c)); return nil; }
static id rej_id_arg(id self, SEL c, void* x) { return rej_id(self, c); }
static void* rej_ptr(id self, SEL c) { rej_id(self, c); return NULL; }
static void rej_void(id self, SEL c) { LOG("%s não implementado", sel_getName(c)); }
static void rej_indir(id self, SEL c, id r, uint64_t i) { rej_void(self, c); }
static BOOL no_cap(id self, SEL c) { return NO; }
static id rej_archive(id self, SEL c, id d, NSError** e) {
  if (e) *e = [NSError errorWithDomain:NSCocoaErrorDomain code:NSFeatureUnsupportedError userInfo:@{NSLocalizedDescriptionKey: @"Binary archives não suportados no adaptador TGL"}];
  return nil; }
static id rej_dynlib(id self, SEL c, id in, NSError** e) {
  LOG("%s rejeitado (dynamic libraries não suportadas)", sel_getName(c));
  if (e) *e = [NSError errorWithDomain:MTLDynamicLibraryDomain code:MTLDynamicLibraryErrorUnsupported userInfo:@{NSLocalizedDescriptionKey: @"Dynamic libraries não suportadas no adaptador TGL"}];
  return nil; }
static id buf_desc(id self, SEL c, id d) {
  if (!d) return nil;
  uint64_t len = ((uint64_t(*)(id, SEL))objc_msgSend)(d, g_sel_length);
  uint64_t opt = ((uint64_t(*)(id, SEL))objc_msgSend)(d, g_sel_resourceOptions);
  uint64_t addr = ((uint64_t(*)(id, SEL))objc_msgSend)(d, g_sel_pinnedGPUAddress);
  id dealloc = ((id(*)(id, SEL))objc_msgSend)(d, g_sel_deallocator);
  const void* cont = ((void*(*)(id, SEL))objc_msgSend)(d, g_sel_contents);
  uint64_t page = (uint64_t)getpagesize();
  // R3-P1-L3: reject/do not silently drop macOS 26.7.1 extended MTLBufferDescriptor properties.
  BOOL extUnsafe = NO;
  if ([d respondsToSelector:sel_registerName("alignment")] && ((uint64_t(*)(id, SEL))objc_msgSend)(d, sel_registerName("alignment")) > page) extUnsafe = YES;
  if ([d respondsToSelector:sel_registerName("parentGPUAddress")] && ((uint64_t(*)(id, SEL))objc_msgSend)(d, sel_registerName("parentGPUAddress")) != 0) extUnsafe = YES;
  if ([d respondsToSelector:sel_registerName("parentGPUSize")] && ((uint64_t(*)(id, SEL))objc_msgSend)(d, sel_registerName("parentGPUSize")) != 0) extUnsafe = YES;
  if ([d respondsToSelector:sel_registerName("pointerTag")] && ((uint64_t(*)(id, SEL))objc_msgSend)(d, sel_registerName("pointerTag")) != 0) extUnsafe = YES;
  if ([d respondsToSelector:sel_registerName("addressRanges")] && ((id(*)(id, SEL))objc_msgSend)(d, sel_registerName("addressRanges")) != nil) extUnsafe = YES;
  if ([d respondsToSelector:sel_registerName("iosurface")] && ((id(*)(id, SEL))objc_msgSend)(d, sel_registerName("iosurface")) != nil) extUnsafe = YES;
  if ([d respondsToSelector:sel_registerName("placementSparsePageSize")] && ((uint64_t(*)(id, SEL))objc_msgSend)(d, sel_registerName("placementSparsePageSize")) != 0) extUnsafe = YES;
  if (extUnsafe || (opt & ~0x3ffULL) || (opt & 15) > 1 || ((opt >> 4) & 15) > 2 || ((opt >> 8) & 3) > 2 || addr || dealloc || !len || len > UINT64_MAX - (page - 1)) {
    LOG("newBufferWithDescriptor: opções não suportadas (ext=%d opt=0x%llx addr=%llx len=%llu)", extUnsafe, opt, addr, len); return nil; }
  if (cont) return ((id(*)(id, SEL, const void*, NSUInteger, NSUInteger))g_buf[1])(self, g_sel_buf[1], cont, len, opt);
  return ((id(*)(id, SEL, NSUInteger, NSUInteger))g_buf[0])(self, g_sel_buf[0], len, opt);
}

// modo laboratório: o WindowServer não recebe device da GPU (fica em software); programas de teste continuam recebendo
static IMP g_orig_initport;
static id initport_wrapper(id self, SEL c, unsigned int port) {
  if (!strcmp(getprogname(), "WindowServer") && access(LAB_FLAG, F_OK) == 0) {
    static int logged; if (!logged) { logged = 1; LOG("modo laboratório: WindowServer sem MTLDevice da Iris Xe"); }
    [self release]; return nil;
  }
  return ((id(*)(id, SEL, unsigned int))g_orig_initport)(self, c, port);
}

static BOOL install_entries(void) {
  Class dev = objc_getClass("MTLIGAccelDevice"), buf = objc_getClass("MTLIGAccelBuffer"), tex = objc_getClass("MTLIGAccelTexture");
  if (!dev || !buf || !tex) return NO;
  Method anchor = class_getInstanceMethod(dev, sel_registerName("initWithAcceleratorPort:"));
  Dl_info di;
  if (!anchor || !dladdr((void*)method_getImplementation(anchor), &di)) { LOG("initWithAcceleratorPort: ausente"); return NO; }
  g_drv_base = di.dli_fbase;
  if (!di.dli_fname || !strstr(di.dli_fname, "AppleIntelTGLGraphicsMTLDriver")) {
    uint32_t nimg = _dyld_image_count();
    for (uint32_t i = 0; i < nimg; i++) {
      const char* nm = _dyld_get_image_name(i);
      if (nm && strstr(nm, "AppleIntelTGLGraphicsMTLDriver")) {
        g_drv_base = (const void*)_dyld_get_image_header(i);
        break;
      }
    }
    xe_init_driver_text_bounds(g_drv_base, NULL);
  } else {
    xe_init_driver_text_bounds(g_drv_base, (void*)method_getImplementation(anchor));
  }
  void* mh = dlopen("/System/Library/Frameworks/Metal.framework/Metal", RTLD_NOW | RTLD_LOCAL);
  const uint64_t* sent = mh ? (const uint64_t*)dlsym(mh, "_MTLInvalidResourceIndex") : NULL;
  g_invalid_idx = sent ? *sent : 0;
  const char* leg[6] = {"initWithTexture:pixelFormat:", "initWithTexture:pixelFormat:textureType:levels:slices:", "initWithTexture:pixelFormat:textureType:levels:slices:swizzle:",
    "newTextureViewWithPixelFormat:", "newTextureViewWithPixelFormat:textureType:levels:slices:", "newTextureViewWithPixelFormat:textureType:levels:slices:swizzle:"};
  for (int i = 0; i < 6; i++) {
    g_sel_view[i] = sel_registerName(leg[i]);
    Method m = class_getInstanceMethod(tex, g_sel_view[i]);
    if (!m) { LOG("textura sem %s", leg[i]); return NO; }
    g_view[i] = method_getImplementation(m);
  }
  g_sel_buf[0] = sel_registerName("newBufferWithLength:options:");
  g_sel_buf[1] = sel_registerName("newBufferWithBytes:length:options:");
  g_sel_length = sel_registerName("length");
  g_sel_resourceOptions = sel_registerName("resourceOptions");
  g_sel_pinnedGPUAddress = sel_registerName("pinnedGPUAddress");
  g_sel_deallocator = sel_registerName("deallocator");
  g_sel_contents = sel_registerName("contents");
  Method b0 = class_getInstanceMethod(dev, g_sel_buf[0]), b1 = class_getInstanceMethod(dev, g_sel_buf[1]);
  if (!b0 || !b1) return NO; g_buf[0] = method_getImplementation(b0); g_buf[1] = method_getImplementation(b1);
  struct { Class c; const char* sel; const char* t; IMP imp; } E[] = {
    {dev, "getGlobalMemoryBuffer", "@16@0:8", (IMP)rej_id}, {dev, "getGlobalMemoryBuffer:", "@24@0:8^v16", (IMP)rej_id_arg},
    {dev, "getGlobalMemoryBufferHeader", "^v16@0:8", (IMP)rej_ptr}, {dev, "initializeComputeIndirectCommandBuffers", "v16@0:8", (IMP)rej_void},
    {dev, "newBufferWithDescriptor:", "@24@0:8@16", (IMP)buf_desc}, {buf, "generateIndirectionIndex:resourceIndex:", "v32@0:8@16Q24", (IMP)rej_indir},
    {tex, "initWithTexture:pixelFormat:resourceIndex:", "@40@0:8@16Q24Q32", (IMP)v_initFmt},
    {tex, "initWithTexture:pixelFormat:textureType:levels:slices:resourceIndex:", "@80@0:8@16Q24Q32{_NSRange=QQ}40{_NSRange=QQ}56Q72", (IMP)v_initRange},
    {tex, "initWithTexture:pixelFormat:textureType:levels:slices:swizzle:resourceIndex:", "@84@0:8@16Q24Q32{_NSRange=QQ}40{_NSRange=QQ}56{?=CCCC}72Q76", (IMP)v_initSwz},
    {tex, "newTextureViewWithPixelFormat:resourceIndex:", "@32@0:8Q16Q24", (IMP)v_newFmt},
    {tex, "newTextureViewWithPixelFormat:textureType:levels:slices:resourceIndex:", "@72@0:8Q16Q24{_NSRange=QQ}32{_NSRange=QQ}48Q64", (IMP)v_newRange},
    {tex, "newTextureViewWithPixelFormat:textureType:levels:slices:swizzle:resourceIndex:", "@76@0:8Q16Q24{_NSRange=QQ}32{_NSRange=QQ}48{?=CCCC}64Q68", (IMP)v_newSwz}};
  int added = 0;
  for (unsigned i = 0; i < sizeof(E) / sizeof(E[0]); i++) if (class_addMethod(E[i].c, sel_registerName(E[i].sel), E[i].imp, E[i].t)) added++;
  const char* caps[] = {"supportsDynamicAttributeStride", "supportsCMPIndirectCommandBuffers", "supportsMeshShaders", "supportsMeshShadersInICB", "supportsBinaryArchives",
    "supportsAIRNTBinaryArchiveSpecializedFunctions", "supportsAIRNTBinaryArchiveFunctionPointers", "supportsAIRNTBinaryArchiveStitchedFunctions",
    "supportsDynamicLibraries", "supportsRenderDynamicLibraries"};
  for (unsigned i = 0; i < sizeof(caps) / sizeof(caps[0]); i++) class_replaceMethod(dev, sel_registerName(caps[i]), (IMP)no_cap, "c16@0:8");
  class_replaceMethod(dev, sel_registerName("newBinaryArchiveWithDescriptor:error:"), (IMP)rej_archive, "@32@0:8@16^@24");
  class_replaceMethod(dev, sel_registerName("newDynamicLibrary:error:"), (IMP)rej_dynlib, "@32@0:8@16^@24");
  class_replaceMethod(dev, sel_registerName("newDynamicLibraryWithURL:error:"), (IMP)rej_dynlib, "@32@0:8@16^@24");
  IMP curInitPort = method_getImplementation(anchor);
  if (curInitPort != (IMP)initport_wrapper && !g_orig_initport) {
    g_orig_initport = curInitPort;
    __atomic_thread_fence(__ATOMIC_RELEASE);
    method_setImplementation(anchor, (IMP)initport_wrapper);
  }
  LOG_VERBOSE("%d métodos adicionados, caps/dynlib/archive desligados (índice inválido=%llu, driver base=%p, text=[%p,%p))",
              added, g_invalid_idx, g_drv_base, (void*)g_drv_text_lo, (void*)g_drv_text_hi);
  return YES;
}

static BOOL install_pd(void) {
  Class cp = objc_getClass("MTLRenderPipelineDescriptorInternal"), ca = objc_getClass("MTLRenderPipelineColorAttachmentDescriptorInternal");
  SEL s = sel_registerName("_descriptorPrivate");
  Method mp = cp ? class_getInstanceMethod(cp, s) : NULL, ma = ca ? class_getInstanceMethod(ca, s) : NULL;
  if (!mp || !ma) return NO;
  g_layout_ok = check_layout();
  IMP curPd = method_getImplementation(mp);
  IMP curAtt = method_getImplementation(ma);
  if (curPd != (IMP)pd_wrapper && !g_orig_pd) {
    g_orig_pd = curPd;
    __atomic_thread_fence(__ATOMIC_RELEASE);
    method_setImplementation(mp, (IMP)pd_wrapper);
  }
  if (curAtt != (IMP)att_wrapper && !g_orig_att) {
    g_orig_att = curAtt;
    __atomic_thread_fence(__ATOMIC_RELEASE);
    method_setImplementation(ma, (IMP)att_wrapper);
  }
  return YES;
}

// Metal(Tahoe): -[MTLCompiler releaseHashMaps:] crashava com valor inválido no mapa. Mantido da v7: registra e NÃO libera (vaza).
static int safe_read(const void* a, void* buf, size_t n) {
  mach_vm_size_t out = 0; return mach_vm_read_overwrite(mach_task_self(), (mach_vm_address_t)a, n, (mach_vm_address_t)buf, &out) == KERN_SUCCESS && out == n;
}
static void rhm_wrapper(id self, SEL _cmd, void* map) {
  if (__builtin_expect(!g_xe_verbose, 1)) return;
  static int logged;
  void* node = NULL; int n = 0;
  if (map && safe_read((char*)map + 0x10, &node, 8)) {
    while (node && n < 64) {
      uint64_t w[4] = {0, 0, 0, 0};
      if (!safe_read(node, w, 32)) { if (logged < 40) LOG("hashMap nó=%p ILEGÍVEL", node); break; }
      uint64_t isa = 0; int ok = w[3] && safe_read((void*)w[3], &isa, 8);
      if (logged < 40) LOG("hashMap[%d] nó=%p k0=%llx k1=%llx valor=%p isa=%s%llx", n, node, w[1], w[2], (void*)w[3], ok ? "" : "ILEGÍVEL/", ok ? isa : 0ULL);
      logged++; node = (void*)w[0]; n++;
    }
  }
}
static BOOL install_rhm(void) {
  Class c = objc_getClass("MTLCompiler"); Method m = c ? class_getInstanceMethod(c, sel_registerName("releaseHashMaps:")) : NULL;
  if (!m) return NO;
  method_setImplementation(m, (IMP)rhm_wrapper); return YES;
}

// v9: registrador de crash. Em SIGSEGV/SIGBUS/SIGABRT/SIGILL grava no log o endereço da falha, registradores e a pilha
// simbolizada (imagem+offset+símbolo), depois devolve o sinal ao comportamento padrão (o processo morre como antes).
static const char* xe_basename(const char* path) {
  if (!path) return "?";
  const char* s = strrchr(path, '/');
  return s ? (s + 1) : path;
}
static void xe_sig_write_hex(int fd, uint64_t v) {
  char buf[18]; buf[0] = '0'; buf[1] = 'x';
  static const char hx[] = "0123456789abcdef";
  for (int i = 0; i < 16; ++i) buf[2 + i] = hx[(v >> (60 - i * 4)) & 0xf];
  (void)write(fd, buf, sizeof(buf));
}
static void crash_handler(int sig, siginfo_t* si, void* uc_) {
  // P1-U6: strictly async-signal-safe handler (no dladdr/backtrace/malloc/stdio/syslog).
  g_in_crash = 1;
  (void)write(STDERR_FILENO, "xedrv CRASH sig=", 16);
  xe_sig_write_hex(STDERR_FILENO, (uint64_t)(uint32_t)sig);
  (void)write(STDERR_FILENO, " addr=", 6);
  xe_sig_write_hex(STDERR_FILENO, si ? (uint64_t)(uintptr_t)si->si_addr : 0ULL);
  ucontext_t* uc = (ucontext_t*)uc_;
  if (uc && uc->uc_mcontext) {
    (void)write(STDERR_FILENO, " rip=", 5);
    xe_sig_write_hex(STDERR_FILENO, uc->uc_mcontext->__ss.__rip);
  }
  (void)write(STDERR_FILENO, "\n", 1);
  _exit(128 + (sig & 0x7f));
}

static void install_crash(void) {
  struct sigaction sa; memset(&sa, 0, sizeof sa);
  sa.sa_sigaction = crash_handler; sa.sa_flags = SA_SIGINFO | SA_RESETHAND;
  sigemptyset(&sa.sa_mask);
  int sigs[] = {SIGSEGV, SIGBUS, SIGILL, SIGABRT};
  for (unsigned i = 0; i < 4; i++) {
    struct sigaction old;
    if (sigaction(sigs[i], NULL, &old) != 0) continue;
    if ((old.sa_flags & SA_SIGINFO) || old.sa_handler != SIG_DFL) continue;   // the process has its own handler: leave it
    sigaction(sigs[i], &sa, NULL);
  }
}

// v12 (19/10): sem compressão de textura. O hang do RCS era um render-target FAST CLEAR (3DSTATE_PS com
// "Render Target Fast Clear Enable") e um clear de stencil comprimido (3DSTATE_WM_HZ_OP), que dependem da
// tabela AUX (AUX-TT), não configurada no RPL. O jeito oficial do Metal de pedir "sem compressão" é
// allowGPUOptimizedContents = NO no descritor; o driver TGL consulta essa propriedade.
static IMP g_tex_dev, g_tex_dev_ios, g_tex_heap, g_tex_heap_off, g_heap_size;
static Class g_cls_tex_desc;
static SEL g_sel_allowGPUOpt, g_sel_setAllowGPUOpt, g_sel_heapTexSizeAndAlign, g_sel_gpuAddress;
static int g_tex_desc_has_allow_opt;
static int g_nowidepitch;

static inline MTLTextureDescriptor* sem_compressao_owned(MTLTextureDescriptor* d, BOOL* outOwned) {
  *outOwned = NO;
  if (__builtin_expect(!d, 0)) return nil;
  if (__builtin_expect(g_tex_desc_has_allow_opt && object_getClass(d) == g_cls_tex_desc, 1)) {
    if (!((BOOL(*)(id, SEL))objc_msgSend)(d, g_sel_allowGPUOpt)) return d;
  } else {
    if (!g_sel_setAllowGPUOpt) {
      g_sel_allowGPUOpt = sel_registerName("allowGPUOptimizedContents");
      g_sel_setAllowGPUOpt = sel_registerName("setAllowGPUOptimizedContents:");
    }
    if (![d respondsToSelector:g_sel_setAllowGPUOpt]) return d;
    if ([d respondsToSelector:g_sel_allowGPUOpt] && !((BOOL(*)(id, SEL))objc_msgSend)(d, g_sel_allowGPUOpt)) return d;
  }
  MTLTextureDescriptor* c = [d copy];
  ((void(*)(id, SEL, BOOL))objc_msgSend)(c, g_sel_setAllowGPUOpt, NO);
  *outOwned = YES;
  return c;
}
// v13: registrador de texturas. v21: only runs on failure (!r) or when XE_LOG=1.
#define TSTAT 256
static struct { int via; unsigned long fmt; uint32_t iosf; int ok; long n; } g_ts[TSTAT]; static int g_tsn;
static os_unfair_lock g_tsm = OS_UNFAIR_LOCK_INIT;
static __attribute__((noinline)) void tex_stat(int via, MTLTextureDescriptor* d, void* io, NSUInteger pl, id r) {
  if (!d) return;
  uint32_t iosf = io ? IOSurfaceGetPixelFormat((IOSurfaceRef)io) : 0;
  int ok = r != nil, i; long n = 0;
  os_unfair_lock_lock(&g_tsm);
  for (i = 0; i < g_tsn; i++) if (g_ts[i].via == via && g_ts[i].fmt == d.pixelFormat && g_ts[i].iosf == iosf && g_ts[i].ok == ok) break;
  if (i == g_tsn && g_tsn < TSTAT) { g_ts[i].via = via; g_ts[i].fmt = d.pixelFormat; g_ts[i].iosf = iosf; g_ts[i].ok = ok; g_tsn++; }
  if (i < TSTAT) n = ++g_ts[i].n;
  os_unfair_lock_unlock(&g_tsm);
  if (!ok || (g_xe_verbose && (n <= 3 || (n & (n - 1)) == 0)))
    LOG("TEX via=%s fmt=%lu %lux%lu mips=%lu usage=0x%lx storage=%lu type=%lu ios=0x%08x plano=%lu -> %s (n=%ld)",
        via == 0 ? "dev" : via == 1 ? "iosurface" : via == 2 ? "heap" : "heapoff", (unsigned long)d.pixelFormat,
        (unsigned long)d.width, (unsigned long)d.height, (unsigned long)d.mipmapLevelCount, (unsigned long)d.usage,
        (unsigned long)d.storageMode, (unsigned long)d.textureType,
        iosf,
        (unsigned long)pl, ok ? "ok" : "NIL", n);
}
// v17 (21/10): RELÓGIO DA TELA DE BLOQUEIO.
static int g_s64_off; static long g_s64_n;
static uint64_t xe_gpuaddr(id t) {
  SEL sg = g_sel_gpuAddress ? g_sel_gpuAddress : (g_sel_gpuAddress = sel_registerName("gpuAddress"));
  return [t respondsToSelector:sg] ? ((uint64_t(*)(id, SEL))objc_msgSend)(t, sg) : 0;
}
static __attribute__((noinline)) id xe_realinha64k_slow(id dev, id r, MTLTextureDescriptor* d, MTLPixelFormat f) {
  if (d.storageMode != MTLStorageModePrivate || !(d.usage & MTLTextureUsageRenderTarget)) return r;
  uint64_t ga = xe_gpuaddr(r);
  if (!ga || !(ga & 0xffff)) return r;
  SEL selHsa = g_sel_heapTexSizeAndAlign ? g_sel_heapTexSizeAndAlign : (g_sel_heapTexSizeAndAlign = sel_registerName("heapTextureSizeAndAlignWithDescriptor:"));
  MTLSizeAndAlign sa = ((MTLSizeAndAlign(*)(id, SEL, id))objc_msgSend)(dev, selHsa, d);
  if (!sa.size) return r;
  MTLHeapDescriptor* hd = [MTLHeapDescriptor new];
  hd.storageMode = MTLStorageModePrivate; hd.cpuCacheMode = d.cpuCacheMode; hd.size = (sa.size + 0xffff) & ~(NSUInteger)0xffff;
  if ([hd respondsToSelector:@selector(setHazardTrackingMode:)]) hd.hazardTrackingMode = MTLHazardTrackingModeTracked;
  id<MTLHeap> h = [dev newHeapWithDescriptor:hd];
  [hd release];
  id t = h ? [h newTextureWithDescriptor:d] : nil;
  uint64_t gb = t ? xe_gpuaddr(t) : 0;
  if (!t || (gb & 0xffff)) {
    long n = __sync_add_and_fetch(&g_s64_n, 1);
    if (n <= 8) LOG("STENCIL64K %lux%lu fmt=%lu em 0x%llx: heap falhou (heap=%p tex=%p 0x%llx), mantida a original", (unsigned long)d.width,
        (unsigned long)d.height, (unsigned long)f, ga, h, t, gb);
    [t release]; [h release]; return r;
  }
  if (r && [r label]) [t setLabel:[r label]];
  [r release]; [h release];   // a textura mantém o heap vivo
  if (__builtin_expect(g_xe_verbose, 0)) {
    long n = __sync_add_and_fetch(&g_s64_n, 1);
    if (n <= 4 || (n & (n - 1)) == 0)
      LOG("STENCIL64K %lux%lu fmt=%lu estava em 0x%llx (não alinhado a 64 KB) -> heap próprio em 0x%llx (n=%ld)",
          (unsigned long)d.width, (unsigned long)d.height, (unsigned long)f, ga, gb, n);
  }
  return t;
}
static inline id xe_realinha64k(id dev, id r, MTLTextureDescriptor* d) {
  if (__builtin_expect(g_s64_off || !r || !d, 0)) return r;
  MTLPixelFormat f = d.pixelFormat;
  if (__builtin_expect(f != MTLPixelFormatStencil8 && f != MTLPixelFormatX32_Stencil8, 1)) return r;
  return xe_realinha64k_slow(dev, r, d, f);
}
static id w_tex_dev(id s, SEL c, MTLTextureDescriptor* d) {
  BOOL owned = NO;
  MTLTextureDescriptor* dd = sem_compressao_owned(d, &owned);
  id r = ((id(*)(id, SEL, id))g_tex_dev)(s, c, dd);
  r = xe_realinha64k(s, r, dd);
  if (owned) [dd release];
  if (__builtin_expect(!r || g_xe_verbose, 0)) tex_stat(0, d, NULL, 0, r);
  return r;
}
// v18 (23/10): IOSurface com bytesPerRow >= 32768.
static long g_wide_n;
static id xe_tex_largo(id dev, MTLTextureDescriptor* d, IOSurfaceRef s, NSUInteger pl) {
  if (__builtin_expect(!s || !d || g_nowidepitch, 0)) return nil;
  size_t np = IOSurfaceGetPlaneCount(s);
  if (np > 0 && pl >= np) return nil;
  size_t bpr = np ? IOSurfaceGetBytesPerRowOfPlane(s, pl) : IOSurfaceGetBytesPerRow(s);
  if (__builtin_expect(bpr < 32768, 1) || d.textureType != MTLTextureType2D || d.mipmapLevelCount != 1 || d.sampleCount != 1) return nil;
  NSUInteger al = [dev minimumLinearTextureAlignmentForPixelFormat:d.pixelFormat];
  char* base = (char*)IOSurfaceGetBaseAddress(s);
  if (!base) return nil;
  char* planeBase = np ? (char*)IOSurfaceGetBaseAddressOfPlane(s, pl) : base;
  if (!planeBase || planeBase < base) return nil;
  size_t off = (size_t)(planeBase - base);
  size_t allocSz = IOSurfaceGetAllocSize(s);
  if (allocSz == 0 || off >= allocSz || allocSz > (SIZE_MAX - 4095u)) return nil;
  size_t h = (size_t)d.height;
  if (h == 0 || bpr > (SIZE_MAX / h) || bpr * h > (allocSz - off)) return nil;
  size_t len = (allocSz + 4095u) & ~(size_t)4095u;
  if (!al || ((uintptr_t)base & 4095u) || (bpr % al) || (off % al)) {
    if (__sync_add_and_fetch(&g_wide_n, 1) <= 8) LOG("PITCH LARGO bpr=%zu off=%zu al=%lu: não alinhado, caminho original", bpr, off, (unsigned long)al);
    return nil;
  }
  CFRetain(s);
  id<MTLBuffer> b = [dev newBufferWithBytesNoCopy:base length:len options:MTLResourceStorageModeShared
                                      deallocator:^(void* p, NSUInteger l) { (void)p; (void)l; CFRelease(s); }];
  if (!b) { CFRelease(s); return nil; }
  MTLTextureDescriptor* dd = [d copy];
  dd.storageMode = MTLStorageModeShared;
  dd.resourceOptions = (dd.resourceOptions & ~MTLResourceStorageModeMask) | MTLResourceStorageModeShared;
  id t = [b newTextureWithDescriptor:dd offset:off bytesPerRow:bpr];
  [dd release]; [b release];
  if (__builtin_expect(g_xe_verbose, 0)) {
    long n = __sync_add_and_fetch(&g_wide_n, 1);
    if (n <= 8 || (n & (n - 1)) == 0)
      LOG("PITCH LARGO %lux%lu fmt=%lu plano=%lu bpr=%zu -> textura linear %p (n=%ld)", (unsigned long)d.width,
          (unsigned long)d.height, (unsigned long)d.pixelFormat, (unsigned long)pl, bpr, t, n);
  }
  return t;
}
static id w_tex_dev_ios(id s, SEL c, MTLTextureDescriptor* d, void* io, NSUInteger pl) {
  BOOL owned = NO;
  MTLTextureDescriptor* dd = sem_compressao_owned(d, &owned);
  id r = xe_tex_largo(s, dd, (IOSurfaceRef)io, pl);
  if (!r) r = ((id(*)(id, SEL, id, void*, NSUInteger))g_tex_dev_ios)(s, c, dd, io, pl);
  if (owned) [dd release];
  if (__builtin_expect(!r || g_xe_verbose, 0)) tex_stat(1, d, io, pl, r);
  return r;
}
static id w_tex_heap(id s, SEL c, MTLTextureDescriptor* d) {
  BOOL owned = NO;
  MTLTextureDescriptor* dd = sem_compressao_owned(d, &owned);
  id r = ((id(*)(id, SEL, id))g_tex_heap)(s, c, dd);
  if (owned) [dd release];
  if (__builtin_expect(!r || g_xe_verbose, 0)) tex_stat(2, d, NULL, 0, r);
  return r;
}
static id w_tex_heap_off(id s, SEL c, MTLTextureDescriptor* d, NSUInteger off) {
  BOOL owned = NO;
  MTLTextureDescriptor* dd = sem_compressao_owned(d, &owned);
  id r = ((id(*)(id, SEL, id, NSUInteger))g_tex_heap_off)(s, c, dd, off);
  if (owned) [dd release];
  if (__builtin_expect(!r || g_xe_verbose, 0)) tex_stat(3, d, NULL, 0, r);
  return r;
}
static MTLSizeAndAlign w_heap_size(id s, SEL c, MTLTextureDescriptor* d) {
  BOOL owned = NO;
  MTLTextureDescriptor* dd = sem_compressao_owned(d, &owned);
  MTLSizeAndAlign sa = ((MTLSizeAndAlign(*)(id, SEL, id))g_heap_size)(s, c, dd);
  if (owned) [dd release];
  return sa;
}
static IMP troca_into(Class k, const char* sel, IMP nova, IMP* slot) {
  Method m = k ? class_getInstanceMethod(k, sel_registerName(sel)) : NULL;
  if (!m) { LOG("sem %s", sel); return NULL; }
  IMP orig = method_getImplementation(m);
  if (slot) {
    *slot = orig;
    __atomic_thread_fence(__ATOMIC_RELEASE);
  }
  method_setImplementation(m, nova);
  return orig;
}
static void install_nocomp(void) {
  g_s64_off = getenv("XE_STENCIL_NATIVO") != NULL;
  g_nowidepitch = getenv("XE_NOWIDEPITCH") != NULL;
  g_sel_allowGPUOpt = sel_registerName("allowGPUOptimizedContents");
  g_sel_setAllowGPUOpt = sel_registerName("setAllowGPUOptimizedContents:");
  g_sel_heapTexSizeAndAlign = sel_registerName("heapTextureSizeAndAlignWithDescriptor:");
  g_sel_gpuAddress = sel_registerName("gpuAddress");
  g_cls_tex_desc = objc_getClass("MTLTextureDescriptorInternal");
  g_tex_desc_has_allow_opt = (g_cls_tex_desc && class_respondsToSelector(g_cls_tex_desc, g_sel_setAllowGPUOpt) &&
                              class_respondsToSelector(g_cls_tex_desc, g_sel_allowGPUOpt)) ? 1 : 0;
  if (getenv("XE_COMPRESSAO")) { LOG("compressão mantida (XE_COMPRESSAO)"); return; }
  Class dev = objc_getClass("MTLIGAccelDevice"), heap = objc_getClass("MTLIGAccelHeap");
  (void)troca_into(dev, "newTextureWithDescriptor:", (IMP)w_tex_dev, &g_tex_dev);
  (void)troca_into(dev, "newTextureWithDescriptor:iosurface:plane:", (IMP)w_tex_dev_ios, &g_tex_dev_ios);
  (void)troca_into(heap, "newTextureWithDescriptor:", (IMP)w_tex_heap, &g_tex_heap);
  (void)troca_into(heap, "newTextureWithDescriptor:atOffset:", (IMP)w_tex_heap_off, &g_tex_heap_off);
  (void)troca_into(dev, "heapTextureSizeAndAlignWithDescriptor:", (IMP)w_heap_size, &g_heap_size);
  LOG_VERBOSE("sem compressão: dev=%d ios=%d heap=%d heapoff=%d heapsize=%d", !!g_tex_dev, !!g_tex_dev_ios, !!g_tex_heap, !!g_tex_heap_off, !!g_heap_size);
}


// v14 (20/10): registra criação de pipelines (render/compute) em _MTLDevice; grava TODAS as falhas com o erro do
// compilador e uma amostra dos sucessos (funções vertex/fragment, formatos de cor).
static IMP g_rp_err, g_rp_opt, g_rp_cb, g_rp_optcb, g_cp_err;
static long g_rp_ok, g_rp_fail;
static void rp_log_snap(NSString* vf, NSString* ff, MTLPixelFormat c0, int blend, id r, NSError* e, const char* via) {
  if (__builtin_expect(r != nil && !g_xe_verbose, 1)) return;
  if (r) { long n = __sync_add_and_fetch(&g_rp_ok, 1); if (n > 6 && (n & (n - 1))) return; }
  else __sync_add_and_fetch(&g_rp_fail, 1);
  LOG("PIPE %s %s vf=%s ff=%s cor0=%lu blend=%d ok=%ld falhas=%ld %s", via, r ? "ok" : "FALHOU", vf ? vf.UTF8String : "-",
      ff ? ff.UTF8String : "-", (unsigned long)c0, blend, g_rp_ok, g_rp_fail,
      e ? [[e description] substringToIndex:MIN((NSUInteger)600, [[e description] length])].UTF8String : "");
}
static void rp_log(MTLRenderPipelineDescriptor* d, id r, NSError* e, const char* via) {
  if (__builtin_expect(r != nil && !g_xe_verbose, 1)) return;
  MTLRenderPipelineColorAttachmentDescriptor* a0 = d ? d.colorAttachments[0] : nil;
  rp_log_snap(d ? d.vertexFunction.name : nil, d ? d.fragmentFunction.name : nil,
              a0 ? a0.pixelFormat : MTLPixelFormatInvalid, a0 ? (int)a0.blendingEnabled : 0, r, e, via);
}
static id w_rp_err(id s, SEL c, MTLRenderPipelineDescriptor* d, NSError** e) {
  NSError* le = nil; id r = ((id(*)(id, SEL, id, NSError**))g_rp_err)(s, c, d, &le); rp_log(d, r, le, "sync"); if (e) *e = le; return r; }
static id w_rp_opt(id s, SEL c, MTLRenderPipelineDescriptor* d, NSUInteger o, id* refl, NSError** e) {
  NSError* le = nil; id r = ((id(*)(id, SEL, id, NSUInteger, id*, NSError**))g_rp_opt)(s, c, d, o, refl, &le); rp_log(d, r, le, "sync-opt"); if (e) *e = le; return r; }
static void w_rp_cb(id s, SEL c, MTLRenderPipelineDescriptor* d, void (^h)(id, NSError*)) {
  // Snapshot immutable metadata on the calling thread; Metal allows callers to mutate d immediately after return.
  NSString* vf = d ? [d.vertexFunction.name copy] : nil;
  NSString* ff = d ? [d.fragmentFunction.name copy] : nil;
  MTLRenderPipelineColorAttachmentDescriptor* a0 = d ? d.colorAttachments[0] : nil;
  MTLPixelFormat c0 = a0 ? a0.pixelFormat : MTLPixelFormatInvalid;
  int blend = a0 ? (int)a0.blendingEnabled : 0;
  void (^h2)(id, NSError*) = ^(id r, NSError* e) {
    rp_log_snap(vf, ff, c0, blend, r, e, "async");
    [vf release]; [ff release];
    if (h) h(r, e);
  };
  ((void(*)(id, SEL, id, id))g_rp_cb)(s, c, d, h2); }
static void w_rp_optcb(id s, SEL c, MTLRenderPipelineDescriptor* d, NSUInteger o, void (^h)(id, id, NSError*)) {
  NSString* vf = d ? [d.vertexFunction.name copy] : nil;
  NSString* ff = d ? [d.fragmentFunction.name copy] : nil;
  MTLRenderPipelineColorAttachmentDescriptor* a0 = d ? d.colorAttachments[0] : nil;
  MTLPixelFormat c0 = a0 ? a0.pixelFormat : MTLPixelFormatInvalid;
  int blend = a0 ? (int)a0.blendingEnabled : 0;
  void (^h2)(id, id, NSError*) = ^(id r, id refl, NSError* e) {
    rp_log_snap(vf, ff, c0, blend, r, e, "async-opt");
    [vf release]; [ff release];
    if (h) h(r, refl, e);
  };
  ((void(*)(id, SEL, id, NSUInteger, id))g_rp_optcb)(s, c, d, o, h2); }
static id w_cp_err(id s, SEL c, id fn, NSError** e) {
  NSError* le = nil; id r = ((id(*)(id, SEL, id, NSError**))g_cp_err)(s, c, fn, &le);
  if (!r) LOG("COMPUTE FALHOU fn=%s %s", [[fn name] UTF8String], le ? [[le description] UTF8String] : "");
  if (e) *e = le; return r; }
static void install_pipelog(void) {
  Class D = objc_getClass("_MTLDevice"); if (!D) { LOG("sem _MTLDevice"); return; }
  (void)troca_into(D, "newRenderPipelineStateWithDescriptor:error:", (IMP)w_rp_err, &g_rp_err);
  (void)troca_into(D, "newRenderPipelineStateWithDescriptor:options:reflection:error:", (IMP)w_rp_opt, &g_rp_opt);
  (void)troca_into(D, "newRenderPipelineStateWithDescriptor:completionHandler:", (IMP)w_rp_cb, &g_rp_cb);
  (void)troca_into(D, "newRenderPipelineStateWithDescriptor:options:completionHandler:", (IMP)w_rp_optcb, &g_rp_optcb);
  (void)troca_into(D, "newComputePipelineStateWithFunction:error:", (IMP)w_cp_err, &g_cp_err);
  LOG_VERBOSE("registrador de pipelines: %d %d %d %d %d", !!g_rp_err, !!g_rp_opt, !!g_rp_cb, !!g_rp_optcb, !!g_cp_err);
}

// v15 (20/10): ÍCONES VAZIOS. O CoreAnimation cria texturas zero-copy sobre a memória das imagens com
// -[MTLIOAccelDevice newTiledTextureWithBytesNoCopy:length:(deallocator:)descriptor:offset:bytesPerRow:]; para imagens no
// espaço de cor do destino o offset é 0x20 (cabeçalho do buffer da imagem) e a GPU (driver TGL no RPL) não lê textura
// linear nesse offset -> camada invisível (ícones do Finder, fundos de DMG, conteúdo f16 estendido). Com offset não
// alinhado a 256, cria textura própria (managed) com CÓPIA dos pixels; o deallocator do chamador roda quando a nossa
// textura for liberada. Provado com ~/xe/build/xe-carender (CARenderer). XE_NOCOPY_ZERO=1 desliga.
@interface XeDeallocV15 : NSObject { void (^_b)(void*, NSUInteger); void* _p; NSUInteger _n; } - (id)initWithBlock:(id)b ptr:(void*)p len:(NSUInteger)n; @end
@implementation XeDeallocV15
- (id)initWithBlock:(id)b ptr:(void*)p len:(NSUInteger)n { if ((self = [super init])) { _b = [b copy]; _p = p; _n = n; } return self; }
- (void)dealloc { if (_b) { _b(_p, _n); [_b release]; } [super dealloc]; }
@end
static IMP g_nc3, g_nc4; static long g_nc_n;
static const void* kNcDealloc = &kNcDealloc;
static BOOL nc_precisa(MTLTextureDescriptor* d, NSUInteger off) {
  return (off & 255) != 0 && d.textureType == MTLTextureType2D && d.mipmapLevelCount == 1 && d.arrayLength == 1;
}
static uint64_t g_stat_nocopy_span_rejects;
static NSUInteger xe_uncompressed_bpp(MTLPixelFormat fmt) {
  switch (fmt) {
    case MTLPixelFormatA8Unorm: case MTLPixelFormatR8Unorm: case MTLPixelFormatR8Unorm_sRGB:
    case MTLPixelFormatR8Snorm: case MTLPixelFormatR8Uint: case MTLPixelFormatR8Sint:
      return 1;
    case MTLPixelFormatR16Unorm: case MTLPixelFormatR16Snorm: case MTLPixelFormatR16Uint:
    case MTLPixelFormatR16Sint: case MTLPixelFormatR16Float:
    case MTLPixelFormatRG8Unorm: case MTLPixelFormatRG8Unorm_sRGB: case MTLPixelFormatRG8Snorm:
    case MTLPixelFormatRG8Uint: case MTLPixelFormatRG8Sint:
    case MTLPixelFormatB5G6R5Unorm: case MTLPixelFormatA1BGR5Unorm:
    case MTLPixelFormatABGR4Unorm: case MTLPixelFormatBGR5A1Unorm:
      return 2;
    case MTLPixelFormatR32Uint: case MTLPixelFormatR32Sint: case MTLPixelFormatR32Float:
    case MTLPixelFormatRG16Unorm: case MTLPixelFormatRG16Snorm: case MTLPixelFormatRG16Uint:
    case MTLPixelFormatRG16Sint: case MTLPixelFormatRG16Float:
    case MTLPixelFormatRGBA8Unorm: case MTLPixelFormatRGBA8Unorm_sRGB:
    case MTLPixelFormatRGBA8Snorm: case MTLPixelFormatRGBA8Uint: case MTLPixelFormatRGBA8Sint:
    case MTLPixelFormatBGRA8Unorm: case MTLPixelFormatBGRA8Unorm_sRGB:
    case MTLPixelFormatRGB10A2Unorm: case MTLPixelFormatRGB10A2Uint:
    case MTLPixelFormatRG11B10Float: case MTLPixelFormatRGB9E5Float:
    case MTLPixelFormatBGR10A2Unorm: case MTLPixelFormatBGR10_XR: case MTLPixelFormatBGR10_XR_sRGB:
      return 4;
    case MTLPixelFormatRG32Uint: case MTLPixelFormatRG32Sint: case MTLPixelFormatRG32Float:
    case MTLPixelFormatRGBA16Unorm: case MTLPixelFormatRGBA16Snorm: case MTLPixelFormatRGBA16Uint:
    case MTLPixelFormatRGBA16Sint: case MTLPixelFormatRGBA16Float:
    case MTLPixelFormatBGRA10_XR: case MTLPixelFormatBGRA10_XR_sRGB:
      return 8;
    case MTLPixelFormatRGBA32Uint: case MTLPixelFormatRGBA32Sint: case MTLPixelFormatRGBA32Float:
      return 16;
    default:
      return 0; // compressed / planar / unknown -> caller falls back to native
  }
}
static BOOL xe_validate_nocopy_span(NSUInteger len, NSUInteger off, NSUInteger bpr, MTLTextureDescriptor* d) {
  if (!d || d.width == 0 || d.height == 0 || bpr == 0 || off > len) return NO;
  NSUInteger bpp = xe_uncompressed_bpp(d.pixelFormat);
  if (bpp == 0) return NO;
  if (d.width > NSUIntegerMax / bpp) return NO;
  NSUInteger minRowBytes = d.width * bpp;
  if (bpr < minRowBytes) return NO;
  NSUInteger avail = len - off;
  if (minRowBytes > avail) return NO;
  if (d.height > 1) {
    NSUInteger remAfterLastRow = avail - minRowBytes;
    if (d.height - 1 > remAfterLastRow / bpr) return NO;
  }
  return YES;
}
static id nc_copia(id dev, void* ptr, NSUInteger len, MTLTextureDescriptor* d, NSUInteger off, NSUInteger bpr) {
  if (!ptr || !xe_validate_nocopy_span(len, off, bpr, d)) {
    __atomic_fetch_add(&g_stat_nocopy_span_rejects, 1ull, __ATOMIC_RELAXED);
    return nil;
  }
  MTLTextureDescriptor* c = [d copy];
  c.storageMode = MTLStorageModeManaged;
  c.allowGPUOptimizedContents = NO;
  id<MTLTexture> t = [dev newTextureWithDescriptor:c];
  [c release];
  if (!t) return nil;
  [t replaceRegion:MTLRegionMake2D(0, 0, d.width, d.height) mipmapLevel:0 withBytes:(uint8_t*)ptr + off bytesPerRow:bpr];
  if (__builtin_expect(g_xe_verbose, 0)) {
    long n = __sync_add_and_fetch(&g_nc_n, 1);
    if (n <= 4 || (n & (n - 1)) == 0)
      LOG("NOCOPY textura %lux%lu fmt=%lu off=0x%lx bpr=%lu -> cópia alinhada (n=%ld)", (unsigned long)d.width,
          (unsigned long)d.height, (unsigned long)d.pixelFormat, (unsigned long)off, (unsigned long)bpr, n);
  }
  return t;
}
// v19 (25/10): BADGE DO DOCK SEM NÚMERO (#10).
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
static id nc_copia_mip(id dev, void* ptr, NSUInteger len, MTLTextureDescriptor* d, NSUInteger off, NSUInteger bpr) {
  if (!ptr || !xe_validate_nocopy_span(len, off, bpr, d)) {
    __atomic_fetch_add(&g_stat_nocopy_span_rejects, 1ull, __ATOMIC_RELAXED);
    return nil;
  }
  MTLTextureDescriptor* c = [d copy];
  c.storageMode = MTLStorageModeManaged;
  c.allowGPUOptimizedContents = NO;
  c.usage = c.usage | MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;
  id<MTLTexture> t = [dev newTextureWithDescriptor:c];
  [c release];
  if (!t) return nil;
  [t replaceRegion:MTLRegionMake2D(0, 0, d.width, d.height) mipmapLevel:0 withBytes:(uint8_t*)ptr + off bytesPerRow:bpr];
  BOOL ok = NO;
  long cbStatus = 0;
  @autoreleasepool {
    id<MTLCommandQueue> q = xe_mip_queue(dev);
    id<MTLCommandBuffer> cb = [q commandBuffer];
    id<MTLBlitCommandEncoder> e = [cb blitCommandEncoder];
    if (cb && e) {
      XeMipCopy owner = { t, NO };
      XeMipCopy *previous = xe_mip_owner;
      xe_mip_owner = &owner;
      @try { [e generateMipmapsForTexture:t]; }
      @finally { xe_mip_owner = previous; }
      [e endEncoding]; [cb commit]; [cb waitUntilCompleted];
      cbStatus = (long)cb.status;
      ok = (!owner.failed && cb.status == MTLCommandBufferStatusCompleted && cb.error == nil);
    }
  }
  // Do not publish a partially generated texture. Both callers already
  // have a native fallback retaining original no-copy ownership semantics.
  if (!ok) {
    [t release];
    return nil;
  }
  if (__builtin_expect(g_xe_verbose, 0)) {
    long n = __sync_add_and_fetch(&g_mip_n, 1);
    if (n <= 4 || (n & (n - 1)) == 0)
      LOG("MIP textura %lux%lu fmt=%lu níveis=%lu off=0x%lx -> cópia com mipmaps gerados (n=%ld, cb=%ld)",
          (unsigned long)d.width, (unsigned long)d.height, (unsigned long)d.pixelFormat, (unsigned long)d.mipmapLevelCount,
          (unsigned long)off, n, cbStatus);
  }
  return t;
}
static id w_nc3(id s, SEL c, void* ptr, NSUInteger len, MTLTextureDescriptor* d, NSUInteger off, NSUInteger bpr) {
  if (nc_mip(d)) { id t = nc_copia_mip(s, ptr, len, d, off, bpr); if (t) return t; }
  if (nc_precisa(d, off)) { id t = nc_copia(s, ptr, len, d, off, bpr); if (t) return t; }
  return ((id(*)(id, SEL, void*, NSUInteger, id, NSUInteger, NSUInteger))g_nc3)(s, c, ptr, len, d, off, bpr);
}
static id w_nc4(id s, SEL c, void* ptr, NSUInteger len, id dealloc, MTLTextureDescriptor* d, NSUInteger off, NSUInteger bpr) {
  BOOL needMip = nc_mip(d);
  if (needMip || nc_precisa(d, off)) {
    id t = needMip ? nc_copia_mip(s, ptr, len, d, off, bpr) : nc_copia(s, ptr, len, d, off, bpr);
    if (t) {
      if (dealloc) { XeDeallocV15* x = [[XeDeallocV15 alloc] initWithBlock:dealloc ptr:ptr len:len]; objc_setAssociatedObject(t, kNcDealloc, x, OBJC_ASSOCIATION_RETAIN); [x release]; }
      return t;
    }
  }
  return ((id(*)(id, SEL, void*, NSUInteger, id, id, NSUInteger, NSUInteger))g_nc4)(s, c, ptr, len, dealloc, d, off, bpr);
}
static void install_nocopyfix(void) {
  g_mip_off = getenv("XE_MIP_NATIVO") != NULL;
  if (getenv("XE_NOCOPY_ZERO")) { LOG("nocopyfix desligado (XE_NOCOPY_ZERO)"); g_nc3 = (IMP)1; return; }
  Class k = objc_getClass("MTLIOAccelDevice"); if (!k) return;
  (void)troca_into(k, "newTiledTextureWithBytesNoCopy:length:descriptor:offset:bytesPerRow:", (IMP)w_nc3, &g_nc3);
  (void)troca_into(k, "newTiledTextureWithBytesNoCopy:length:deallocator:descriptor:offset:bytesPerRow:", (IMP)w_nc4, &g_nc4);
  LOG_VERBOSE("nocopyfix: %d %d", !!g_nc3, !!g_nc4);
}
// v16 (21/10): CHROME SEM ÍCONES / LOGO COMO BARRA. No driver 16.0.32 o copyFromBuffer:toBuffer: e o fillBuffer usam dois
// caminhos (IGBL::shouldUse2DBlit, driver+0x8bf48): "2D" (comandos do blitter, segmento próprio do command buffer) quando
// (srcOffset - dstOffset) % 64 == 0 e para fills; "3D" (cópia por shader) quando o deslocamento relativo não é múltiplo de 64.
// Neste sistema o trabalho 3D de um command buffer NÃO espera as escritas 2D anteriores do MESMO command buffer (a
// sincronização entre segmentos não funciona): fill/cópia alinhada seguidos de cópia desalinhada ou render -> corrida.
// O Dawn (Chrome/Graphite) zera cada buffer novo com fillBuffer e logo depois sobe os dados com cópias quase todas
// desalinhadas no mesmo encoder: o zero chegava DEPOIS e o index buffer estático do Graphite ficava zerado -> rrects,
// paths e ícones sumiam (por processo, ao acaso; com cache cheio o Chrome inicia mais rápido e perde quase sempre).
// Correção: nenhuma escrita em buffer usa mais o caminho 2D. fillBuffer vira cópia de um buffer-padrão (compartilhado) com
// deslocamento relativo 4, e a cópia alinhada vira duas cópias desalinhadas por um temporário (abaixo); tudo no caminho 3D,
// que fica em ordem com as cópias e renders seguintes. Provas: ~/xe/build/chromecache/tests (fillcopy, paths, fcoff,
// blitrender). XE_FILL_NATIVO=1 desliga tudo; XE_COPIA_NATIVA=1 desliga só a parte das cópias. A causa de fundo (fence
// entre segmentos 2D/3D) é do lado do kernel e continua lá para cópias buffer<->textura pelo caminho 2D (não vistas falhar).
#define XE_PAT_LEN 65536
#define XE_PAT_CACHE_MAX 32
#define XE_PAT_RECENT_MISS_MAX 16
#define XE_PAT_TRANSIENT_CAP 16
#define XE_DEV_CACHE_MAX 8
#define XE_TMP_T0_DATA 131072u
#define XE_TMP_T0_SZ   (XE_TMP_T0_DATA + 128u)
#define XE_TMP_T0_CAP  4u
static IMP g_fill, g_fill4, g_b2b, g_gen_mip; static long g_fill_n;
static Class g_igblit;
static SEL g_sel_copyB2B, g_sel_commandBuffer, g_sel_retainedReferences;
static int g_mip_fix_off;
static uint64_t g_stat_mipfix_calls, g_stat_mipfix_levels, g_stat_mipfix_fallbacks;
static uint64_t g_stat_mipfix_owner_failures, g_stat_mipfix_direct_native_fallbacks, g_stat_mipfix_direct_skipped;
static uint64_t g_stat_unretained_pat_retained, g_stat_unretained_pat_handlers;
static const void *kXeCbPatRetainer = &kXeCbPatRetainer;
@interface XeCbPatternRetainer : NSObject {
  os_unfair_lock _lock;
  id *_bufs;
  size_t _count;
  size_t _cap;
  BOOL _completed;
}
- (void)retainBuffer:(id)buf;
- (void)releaseBuffers;
@end
@implementation XeCbPatternRetainer
- (id)init {
  if ((self = [super init])) {
    _lock = OS_UNFAIR_LOCK_INIT;
    _bufs = NULL; _count = 0; _cap = 0; _completed = NO;
  }
  return self;
}
- (void)retainBuffer:(id)buf {
  if (!buf) return;
  os_unfair_lock_lock(&_lock);
  if (_completed) { os_unfair_lock_unlock(&_lock); return; }
  for (size_t i = 0; i < _count; i++) {
    if (_bufs[i] == buf) { os_unfair_lock_unlock(&_lock); return; }
  }
  if (_count == _cap) {
    size_t ncap = _cap ? _cap * 2 : 16;
    id *nb = (id *)realloc(_bufs, ncap * sizeof(id));
    if (!nb) { os_unfair_lock_unlock(&_lock); return; }
    _bufs = nb; _cap = ncap;
  }
  _bufs[_count++] = [buf retain];
  os_unfair_lock_unlock(&_lock);
  __atomic_fetch_add(&g_stat_unretained_pat_retained, 1ull, __ATOMIC_RELAXED);
}
- (void)releaseBuffers {
  os_unfair_lock_lock(&_lock);
  id *arr = _bufs;
  size_t n = _count;
  _bufs = NULL; _count = 0; _cap = 0; _completed = YES;
  os_unfair_lock_unlock(&_lock);
  for (size_t i = 0; i < n; i++) [arr[i] release];
  free(arr);
}
- (void)dealloc {
  [self releaseBuffers];
  [super dealloc];
}
@end
static os_unfair_lock g_cb_ret_lock = OS_UNFAIR_LOCK_INIT;
static void xe_retain_pattern_for_unretained_cb(id<MTLCommandBuffer> cb, id<MTLBuffer> buf) {
  if (!cb || !buf) return;
  XeCbPatternRetainer *ret = objc_getAssociatedObject(cb, kXeCbPatRetainer);
  BOOL installed = NO;
  if (!ret) {
    os_unfair_lock_lock(&g_cb_ret_lock);
    ret = objc_getAssociatedObject(cb, kXeCbPatRetainer);
    if (!ret) {
      ret = [[XeCbPatternRetainer alloc] init];
      if (ret) {
        objc_setAssociatedObject(cb, kXeCbPatRetainer, ret, OBJC_ASSOCIATION_RETAIN);
        installed = YES;
        [ret release];
      }
    }
    os_unfair_lock_unlock(&g_cb_ret_lock);
  }
  if (!ret) return;
  [ret retainBuffer:buf];
  if (installed) {
    __atomic_fetch_add(&g_stat_unretained_pat_handlers, 1ull, __ATOMIC_RELAXED);
    [cb addCompletedHandler:^(id<MTLCommandBuffer> done) {
      (void)done;
      [ret releaseBuffers];
    }];
  }
}
static inline BOOL xe_cb_retains_refs(id<MTLCommandBuffer> cb) {
  if (!cb) return YES;
  SEL sel = g_sel_retainedReferences ? g_sel_retainedReferences : sel_registerName("retainedReferences");
  if (![cb respondsToSelector:sel]) return YES;
  return ((BOOL (*)(id, SEL))objc_msgSend)(cb, sel);
}
static os_unfair_lock g_patm __attribute__((aligned(64))) = OS_UNFAIR_LOCK_INIT;
typedef struct { uint32_t pat4; id<MTLBuffer> buf; uint64_t lastUsed; } XePatEntry;
typedef struct {
  void* dev;
  id<MTLBuffer> patZero;
  XePatEntry pats[XE_PAT_CACHE_MAX];
  uint32_t patCount;
  uint64_t patClock;
  uint32_t recentMiss[XE_PAT_RECENT_MISS_MAX];
  uint32_t recentMissCursor;
  id<MTLBuffer> transientPats[XE_PAT_TRANSIENT_CAP];
  uint32_t transientPatN;
  id<MTLBuffer> poolT0[XE_TMP_T0_CAP]; uint32_t poolT0N;
} XeDevBlitCache;
static XeDevBlitCache g_dev_caches[XE_DEV_CACHE_MAX] __attribute__((aligned(64)));
// Entries live for the process lifetime. Publish only after the immutable
// device and retained zero buffer are both set. Other fields stay locked.
static XeDevBlitCache *g_zero_ready[XE_DEV_CACHE_MAX] __attribute__((aligned(64)));
static inline id<MTLBuffer> xe_zero_ready(id<MTLDevice> dev) {
  for (int i=0; i<XE_DEV_CACHE_MAX; ++i) {
    XeDevBlitCache *dc=__atomic_load_n(&g_zero_ready[i], __ATOMIC_ACQUIRE);
    if (dc && dc->dev==(void *)dev) return dc->patZero;
  }
  return nil;
}
static uint64_t g_stat_pat_hits __attribute__((aligned(64))), g_stat_pat_misses, g_stat_pat_evicts, g_stat_pat_cached, g_stat_pat_transient_reuses;
static uint64_t g_stat_tmp_hits, g_stat_tmp_misses, g_stat_tmp_inflight_bytes, g_stat_tmp_peak_inflight_bytes;
static uint64_t g_stat_tmp_tier_hits[3], g_stat_tmp_tier_misses[3];
static uint64_t g_stat_b2b_aligned_calls, g_stat_b2b_aligned_bytes;
static inline BOOL xe_is_igblit(id enc) {
  return object_getClass(enc) == g_igblit || [enc isKindOfClass:g_igblit];
}
static inline XeDevBlitCache* xe_dev_cache_locked(id<MTLDevice> dev) {
  void* key = (void*)dev;
  int freeIdx = -1;
  for (int i = 0; i < XE_DEV_CACHE_MAX; i++) {
    if (g_dev_caches[i].dev == key) return &g_dev_caches[i];
    if (freeIdx < 0 && g_dev_caches[i].dev == NULL) freeIdx = i;
  }
  if (freeIdx >= 0) {
    memset(&g_dev_caches[freeIdx], 0, sizeof(XeDevBlitCache));
    g_dev_caches[freeIdx].dev = key;
    return &g_dev_caches[freeIdx];
  }
  return NULL;
}
static void xe_pat_transient_put(id<MTLDevice> dev, id<MTLBuffer> b) {
  if (!b) return;
  BOOL stored = NO;
  os_unfair_lock_lock(&g_patm);
  XeDevBlitCache* dc = xe_dev_cache_locked(dev);
  if (dc && dc->transientPatN < XE_PAT_TRANSIENT_CAP) {
    dc->transientPats[dc->transientPatN++] = b;
    stored = YES;
  }
  os_unfair_lock_unlock(&g_patm);
  if (!stored) [b release];
}
static inline BOOL xe_fill_pat4_words(id<MTLBuffer> b, uint32_t pat4, NSUInteger bytes) {
  if (!b) return NO;
  uint32_t* p = (uint32_t*)b.contents;
  if (!p) return NO;
  NSUInteger words = (bytes + 3) / 4;
  NSUInteger maxWords = (XE_PAT_LEN + 64) / 4;
  if (words > maxWords) words = maxWords;
  for (NSUInteger i = 0; i < words; i++) p[i] = pat4;
#if defined(__x86_64__)
  __asm__ volatile("sfence" ::: "memory");
#endif
  return YES;
}
// Returns a +1 retained pattern buffer. If *outRecycleOnComplete is YES, caller MUST
// attach a command-buffer completion handler returning it to xe_pat_transient_put()
// (so the buffer is recycled only after GPU reads finish, bounding RSS flat!).
static id<MTLBuffer> xe_pattern_acquire(id<MTLDevice> dev, uint32_t pat4, NSUInteger needLen, BOOL canDeferRecycle, BOOL* outRecycleOnComplete) {
  if (outRecycleOnComplete) *outRecycleOnComplete = NO;
  if (!dev) return nil;
  if (__builtin_expect(pat4 == 0, 1)) {
    id<MTLBuffer> ready = xe_zero_ready(dev);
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

  BOOL shouldPromote = NO;
  id<MTLBuffer> recycled = nil;
  os_unfair_lock_lock(&g_patm);
  XeDevBlitCache* dc = xe_dev_cache_locked(dev);
  if (dc) {
    for (uint32_t i = 0; i < dc->patCount; i++) {
      if (dc->pats[i].pat4 == pat4) {
        dc->pats[i].lastUsed = ++dc->patClock;
        id<MTLBuffer> b = [dc->pats[i].buf retain];
        os_unfair_lock_unlock(&g_patm);
        __atomic_fetch_add(&g_stat_pat_hits, 1ull, __ATOMIC_RELAXED);
        return b;
      }
    }
    if (dc->patCount < XE_PAT_CACHE_MAX) {
      shouldPromote = YES;
    } else {
      // 2-hit admission: promote rare pat4 into hot LRU only if seen in recent misses.
      for (uint32_t i = 0; i < XE_PAT_RECENT_MISS_MAX; i++) {
        if (dc->recentMiss[i] == pat4) { shouldPromote = YES; dc->recentMiss[i] = 0; break; }
      }
      if (!shouldPromote) {
        dc->recentMiss[dc->recentMissCursor++ % XE_PAT_RECENT_MISS_MAX] = pat4;
        if (canDeferRecycle && dc->transientPatN > 0) {
          recycled = dc->transientPats[--dc->transientPatN];
          dc->transientPats[dc->transientPatN] = nil;
        }
      }
    }
  }
  os_unfair_lock_unlock(&g_patm);

  if (!shouldPromote && canDeferRecycle) {
    id<MTLBuffer> tb = recycled;
    if (tb) {
      __atomic_fetch_add(&g_stat_pat_transient_reuses, 1ull, __ATOMIC_RELAXED);
    } else {
      tb = [dev newBufferWithLength:XE_PAT_LEN + 64 options:MTLResourceStorageModeShared | MTLResourceCPUCacheModeWriteCombined];
      if (!tb) return nil;
      __atomic_fetch_add(&g_stat_pat_misses, 1ull, __ATOMIC_RELAXED);
    }
    NSUInteger fillBytes = (needLen < XE_PAT_LEN ? needLen : XE_PAT_LEN) + 64;
    if (!xe_fill_pat4_words(tb, pat4, fillBytes)) { [tb release]; return nil; }
    if (outRecycleOnComplete) *outRecycleOnComplete = YES;
    return tb; // +1, caller recycles after GPU completion
  }

  id<MTLBuffer> fresh = [dev newBufferWithLength:XE_PAT_LEN + 64 options:MTLResourceStorageModeShared | MTLResourceCPUCacheModeWriteCombined];
  if (!fresh) return nil;
  if (!xe_fill_pat4_words(fresh, pat4, XE_PAT_LEN + 64)) { [fresh release]; return nil; }
  __atomic_fetch_add(&g_stat_pat_misses, 1ull, __ATOMIC_RELAXED);

  id<MTLBuffer> evicted = nil;
  os_unfair_lock_lock(&g_patm);
  dc = xe_dev_cache_locked(dev);
  if (dc) {
    for (uint32_t i = 0; i < dc->patCount; i++) {
      if (dc->pats[i].pat4 == pat4) {
        dc->pats[i].lastUsed = ++dc->patClock;
        id<MTLBuffer> existing = [dc->pats[i].buf retain];
        os_unfair_lock_unlock(&g_patm);
        [fresh release];
        return existing;
      }
    }
    if (dc->patCount < XE_PAT_CACHE_MAX) {
      uint32_t idx = dc->patCount++;
      dc->pats[idx].pat4 = pat4;
      dc->pats[idx].buf = [fresh retain];
      dc->pats[idx].lastUsed = ++dc->patClock;
      __atomic_fetch_add(&g_stat_pat_cached, 1ull, __ATOMIC_RELAXED);
    } else {
      uint32_t victim = 0;
      uint64_t oldest = dc->pats[0].lastUsed;
      for (uint32_t i = 1; i < XE_PAT_CACHE_MAX; i++) {
        if (dc->pats[i].lastUsed < oldest) { oldest = dc->pats[i].lastUsed; victim = i; }
      }
      evicted = dc->pats[victim].buf;
      dc->pats[victim].pat4 = pat4;
      dc->pats[victim].buf = [fresh retain];
      dc->pats[victim].lastUsed = ++dc->patClock;
      __atomic_fetch_add(&g_stat_pat_evicts, 1ull, __ATOMIC_RELAXED);
    }
  }
  os_unfair_lock_unlock(&g_patm);
  if (evicted) [evicted release];
  return fresh; // +1
}
// Only this encoder-local use may borrow. Published patZero is never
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
static BOOL xe_fill_as_copy(id enc, id<MTLBuffer> buf, NSRange r, uint32_t pat4) {
  if (!g_b2b || !buf || !r.length || !xe_is_igblit(enc)) return NO;
  // P0-4: always fetch cb so unretained CB lifetime tracking protects freshly allocated
  // buffers even when pat4 == 0 (never drop last ref while GPU reads p).
  id<MTLCommandBuffer> cb = g_sel_commandBuffer ? ((id(*)(id, SEL))objc_msgSend)(enc, g_sel_commandBuffer) : nil;
  id<MTLDevice> dev = buf.device;
  BOOL recycleOnComplete = NO;
  BOOL borrowed = NO;
  id<MTLBuffer> p = xe_pattern_for_copy(dev, pat4, r.length, (pat4 != 0 && cb != nil), &recycleOnComplete, &borrowed);
  if (!p) return NO;
  SEL cs = g_sel_copyB2B;
  uint64_t dstGpuBase = xe_gpuaddr(buf);
  for (NSUInteger off = 0; off < r.length; off += XE_PAT_LEN) {
    NSUInteger dst = r.location + off, n = MIN((NSUInteger)XE_PAT_LEN, r.length - off);
    NSUInteger so = ((NSUInteger)dstGpuBase + dst + 4u) & 63u;   // ((so - (gpuBase + dst)) % 64) != 0
    ((void(*)(id, SEL, id, NSUInteger, id, NSUInteger, NSUInteger))g_b2b)(enc, cs, p, so, buf, dst, n);
  }
  if (recycleOnComplete && cb) {
    // Ownership of p (+1) transfers to completion handler -> returned to pool only after GPU finishes reading!
    [cb addCompletedHandler:^(id<MTLCommandBuffer> done) { (void)done; xe_pat_transient_put(dev, p); }];
  } else {
    if (!borrowed && cb && !xe_cb_retains_refs(cb)) {
      // Keep internal non-zero LRU pattern buffer alive until CB completes (or deallocs uncommitted),
      // using a single deduplicated completion handler per command buffer (fixes X3).
      xe_retain_pattern_for_unretained_cb(cb, p);
    }
    if (!borrowed) [p release];
  }
  if (__builtin_expect(g_xe_verbose, 0)) {
    long k = __sync_add_and_fetch(&g_fill_n, 1);
    if (k <= 3 || (k & (k - 1)) == 0) LOG("FILL buffer len=%lu range=%lu+%lu padrão=%08x -> cópia (caminho 3D) (n=%ld)", (unsigned long)buf.length,
        (unsigned long)r.location, (unsigned long)r.length, pat4, k);
  }
  return YES;
}
static void w_fill(id s, SEL c, id<MTLBuffer> b, NSRange r, uint8_t v) {
  if (xe_fill_as_copy(s, b, r, v * 0x01010101u)) return;
  ((void(*)(id, SEL, id, NSRange, uint8_t))g_fill)(s, c, b, r, v); }
static void w_fill4(id s, SEL c, id<MTLBuffer> b, NSRange r, uint32_t v) {
  if (!(r.location & 3) && !(r.length & 3) && xe_fill_as_copy(s, b, r, v)) return;
  ((void(*)(id, SEL, id, NSRange, uint32_t))g_fill4)(s, c, b, r, v); }
// Exact IGBL::shouldUse2DBlit (driver+0x8bf48) + copyBufferToBufferInternal (driver+0x8f9c0) predicate:
// Native driver only enters broken 2D Blit when:
//   1. Effective source and destination offsets (including heap sub-allocation offset) are BOTH 64B-aligned;
//   2. row_bytes = min(4096, n) is a multiple of 4 (i.e., n >= 4096 || (n & 3) == 0);
//   3. Either n <= 128 KiB (0x20000), OR n >= 64 MiB + 4 KiB (0x4001000) with final chunk <= 128 KiB.
// All 128 KiB < n <= 64 MiB + 4095 B copies and all non-64B-aligned offsets natively run on 3D shader!
// Therefore only Tier 0 (128 KiB + 128 B, max 512 KiB/device vs 4.75 MiB in v27m) is ever needed.
static int g_copia_nativa; static long g_b2b_n;
static inline NSUInteger xe_b2b_2d_tail_len(NSUInteger n) {
  if (n == 0) return 0;
  if (n < 4096u) return ((n & 3u) == 0) ? n : 0;
  if (n <= 0x20000u) return n;
  if (n < 0x4001000u) return 0;
  NSUInteger rows = n >> 12;
  NSUInteger rem = n & 0xfffu;
  NSUInteger tail_rows = ((rows - 1u) & 0x3fffu) + 1u;
  NSUInteger tail_bytes = (tail_rows << 12) + rem;
  return (tail_bytes <= 0x20000u) ? tail_bytes : 0;
}
static inline void xe_tmp_track_inflight(NSUInteger sz, bool add) {
  if (add) {
    uint64_t cur = __atomic_add_fetch(&g_stat_tmp_inflight_bytes, (uint64_t)sz, __ATOMIC_RELAXED);
    uint64_t peak = __atomic_load_n(&g_stat_tmp_peak_inflight_bytes, __ATOMIC_RELAXED);
    while (cur > peak && !__atomic_compare_exchange_n(&g_stat_tmp_peak_inflight_bytes, &peak, cur, true, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {}
  } else {
    __atomic_sub_fetch(&g_stat_tmp_inflight_bytes, (uint64_t)sz, __ATOMIC_RELAXED);
  }
}
static id<MTLBuffer> xe_tmp_get(id<MTLDevice> dev, NSUInteger* outSz) {
  const NSUInteger sz = XE_TMP_T0_SZ;
  if (outSz) *outSz = sz;
  id<MTLBuffer> b = nil;
  os_unfair_lock_lock(&g_patm);
  XeDevBlitCache* dc = xe_dev_cache_locked(dev);
  if (dc && dc->poolT0N > 0) {
    b = dc->poolT0[--dc->poolT0N];
    dc->poolT0[dc->poolT0N] = nil;
  }
  os_unfair_lock_unlock(&g_patm);
  if (b) {
    __atomic_fetch_add(&g_stat_tmp_hits, 1ull, __ATOMIC_RELAXED);
    __atomic_fetch_add(&g_stat_tmp_tier_hits[0], 1ull, __ATOMIC_RELAXED);
  } else {
    b = [dev newBufferWithLength:sz options:MTLResourceStorageModePrivate];
    if (b) {
      __atomic_fetch_add(&g_stat_tmp_misses, 1ull, __ATOMIC_RELAXED);
      __atomic_fetch_add(&g_stat_tmp_tier_misses[0], 1ull, __ATOMIC_RELAXED);
    }
  }
  if (b) xe_tmp_track_inflight(sz, true);
  return b; // +1
}
static void xe_tmp_put(id<MTLDevice> dev, NSUInteger sz, id<MTLBuffer> b) {
  xe_tmp_track_inflight(sz, false);
  BOOL stored = NO;
  os_unfair_lock_lock(&g_patm);
  XeDevBlitCache* dc = xe_dev_cache_locked(dev);
  if (dc && dc->poolT0N < XE_TMP_T0_CAP) {
    dc->poolT0[dc->poolT0N++] = b;
    stored = YES;
  }
  os_unfair_lock_unlock(&g_patm);
  if (!stored) [b release];
}
static void w_b2b(id s, SEL c, id<MTLBuffer> src, NSUInteger so, id<MTLBuffer> dst, NSUInteger dof, NSUInteger n) {
  typedef void (*CP)(id, SEL, id, NSUInteger, id, NSUInteger, NSUInteger);
  const NSUInteger tail = xe_b2b_2d_tail_len(n);
  if (__builtin_expect(g_copia_nativa || !tail || !src || !dst || !xe_is_igblit(s), 1)) {
    ((CP)g_b2b)(s, c, src, so, dst, dof, n); return;
  }
  const uint64_t eff_so = (uint64_t)so + xe_gpuaddr(src);
  const uint64_t eff_dof = (uint64_t)dof + xe_gpuaddr(dst);
  if (__builtin_expect(((eff_so | eff_dof) & 63ull) != 0, 1)) {
    ((CP)g_b2b)(s, c, src, so, dst, dof, n); return;
  }
  id<MTLCommandBuffer> cb = ((id(*)(id, SEL))objc_msgSend)(s, g_sel_commandBuffer);
  id<MTLDevice> dev = dst.device;
  NSUInteger tmpSz = 0;
  id<MTLBuffer> tmp = cb ? xe_tmp_get(dev, &tmpSz) : nil;
  if (!tmp) { ((CP)g_b2b)(s, c, src, so, dst, dof, n); return; }
  __atomic_fetch_add(&g_stat_b2b_aligned_calls, 1ull, __ATOMIC_RELAXED);
  __atomic_fetch_add(&g_stat_b2b_aligned_bytes, (uint64_t)tail, __ATOMIC_RELAXED);
  const NSUInteger prefix = n - tail;
  if (__builtin_expect(prefix > 0, 0)) {
    // Prefix is an exact multiple of 64 MiB (0x4000000): guaranteed native 3D shader!
    ((CP)g_b2b)(s, c, src, so, dst, dof, prefix);
  }
  // Bounce only the <= 128 KiB tail through offset 4 of tmp (forces native 3D shader on both hops).
  ((CP)g_b2b)(s, c, src, so + prefix, tmp, 4u, tail);
  ((CP)g_b2b)(s, c, tmp, 4u, dst, dof + prefix, tail);
  // Ownership of tmp (+1) transfers cleanly into xe_tmp_put (stored in pool or released outside lock).
  [cb addCompletedHandler:^(id<MTLCommandBuffer> done) { (void)done; xe_tmp_put(dev, tmpSz, tmp); }];
  if (__builtin_expect(g_xe_verbose, 0)) {
    long q = __sync_add_and_fetch(&g_b2b_n, 1);
    if (q <= 3 || (q & (q - 1)) == 0) LOG("COPIA alinhada %lu bytes (tail=%lu, %lu->%lu) -> 3D (n=%ld)", (unsigned long)n, (unsigned long)tail, (unsigned long)so, (unsigned long)dof, q);
  }
}
__attribute__((visibility("default")))
void xedrv_get_cache_stats(uint64_t* pat_hits, uint64_t* pat_misses, uint64_t* pat_evicts, uint64_t* pat_cached,
                           uint64_t* tmp_hits, uint64_t* tmp_misses, uint64_t* tmp_inflight, uint64_t* tmp_peak,
                           uint64_t* b2b_calls, uint64_t* b2b_bytes) {
  if (pat_hits)     *pat_hits     = __atomic_load_n(&g_stat_pat_hits, __ATOMIC_RELAXED);
  if (pat_misses)   *pat_misses   = __atomic_load_n(&g_stat_pat_misses, __ATOMIC_RELAXED);
  if (pat_evicts)   *pat_evicts   = __atomic_load_n(&g_stat_pat_evicts, __ATOMIC_RELAXED);
  if (pat_cached)   *pat_cached   = __atomic_load_n(&g_stat_pat_cached, __ATOMIC_RELAXED);
  if (tmp_hits)     *tmp_hits     = __atomic_load_n(&g_stat_tmp_hits, __ATOMIC_RELAXED);
  if (tmp_misses)   *tmp_misses   = __atomic_load_n(&g_stat_tmp_misses, __ATOMIC_RELAXED);
  if (tmp_inflight) *tmp_inflight = __atomic_load_n(&g_stat_tmp_inflight_bytes, __ATOMIC_RELAXED);
  if (tmp_peak)     *tmp_peak     = __atomic_load_n(&g_stat_tmp_peak_inflight_bytes, __ATOMIC_RELAXED);
  if (b2b_calls)    *b2b_calls    = __atomic_load_n(&g_stat_b2b_aligned_calls, __ATOMIC_RELAXED);
  if (b2b_bytes)    *b2b_bytes    = __atomic_load_n(&g_stat_b2b_aligned_bytes, __ATOMIC_RELAXED);
}
__attribute__((visibility("default")))
void xedrv_get_cache_stats_v23(uint64_t* pat_transient_reuses,
                               uint64_t* t0_hits, uint64_t* t0_misses,
                               uint64_t* t1_hits, uint64_t* t1_misses,
                               uint64_t* t2_hits, uint64_t* t2_misses) {
  if (pat_transient_reuses) *pat_transient_reuses = __atomic_load_n(&g_stat_pat_transient_reuses, __ATOMIC_RELAXED);
  if (t0_hits)   *t0_hits   = __atomic_load_n(&g_stat_tmp_tier_hits[0], __ATOMIC_RELAXED);
  if (t0_misses) *t0_misses = __atomic_load_n(&g_stat_tmp_tier_misses[0], __ATOMIC_RELAXED);
  if (t1_hits)   *t1_hits   = __atomic_load_n(&g_stat_tmp_tier_hits[1], __ATOMIC_RELAXED);
  if (t1_misses) *t1_misses = __atomic_load_n(&g_stat_tmp_tier_misses[1], __ATOMIC_RELAXED);
  if (t2_hits)   *t2_hits   = __atomic_load_n(&g_stat_tmp_tier_hits[2], __ATOMIC_RELAXED);
  if (t2_misses) *t2_misses = __atomic_load_n(&g_stat_tmp_tier_misses[2], __ATOMIC_RELAXED);
}
__attribute__((visibility("default")))
uint32_t xedrv_depth_compat_abi_version(void) {
  return 1u;
}
__attribute__((visibility("default")))
void xedrv_get_mipfix_stats(uint64_t* fixed_calls, uint64_t* fixed_levels, uint64_t* fallbacks) {
  if (fixed_calls)  *fixed_calls  = __atomic_load_n(&g_stat_mipfix_calls, __ATOMIC_RELAXED);
  if (fixed_levels) *fixed_levels = __atomic_load_n(&g_stat_mipfix_levels, __ATOMIC_RELAXED);
  if (fallbacks)    *fallbacks    = __atomic_load_n(&g_stat_mipfix_fallbacks, __ATOMIC_RELAXED);
}
__attribute__((visibility("default")))
void xedrv_get_mipfix_stats_v30(uint64_t* owner_failures, uint64_t* direct_native_fallbacks,
                                uint64_t* direct_skipped, uint64_t* nocopy_span_rejects,
                                uint64_t* unretained_pat_retained, uint64_t* unretained_pat_handlers) {
  if (owner_failures)          *owner_failures          = __atomic_load_n(&g_stat_mipfix_owner_failures, __ATOMIC_RELAXED);
  if (direct_native_fallbacks) *direct_native_fallbacks = __atomic_load_n(&g_stat_mipfix_direct_native_fallbacks, __ATOMIC_RELAXED);
  if (direct_skipped)          *direct_skipped          = __atomic_load_n(&g_stat_mipfix_direct_skipped, __ATOMIC_RELAXED);
  if (nocopy_span_rejects)     *nocopy_span_rejects     = __atomic_load_n(&g_stat_nocopy_span_rejects, __ATOMIC_RELAXED);
  if (unretained_pat_retained) *unretained_pat_retained = __atomic_load_n(&g_stat_unretained_pat_retained, __ATOMIC_RELAXED);
  if (unretained_pat_handlers) *unretained_pat_handlers = __atomic_load_n(&g_stat_unretained_pat_handlers, __ATOMIC_RELAXED);
}
// Per-call scratch only. No sharing between encoders, queues or in-flight calls.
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
static void w_gen_mip(id s, SEL c, id<MTLTexture> tex) {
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
  __atomic_fetch_add(&g_stat_mipfix_fallbacks, 1ull, __ATOMIC_RELAXED);
  if (xe_mip_owner && xe_mip_owner->texture == tex) {
    xe_mip_failed(tex);
    __atomic_fetch_add(&g_stat_mipfix_owner_failures, 1ull, __ATOMIC_RELAXED);
    return;
  }
  // Direct caller has no synchronous owner: distinguish explicit skip vs native fallback.
  if (getenv("XE_MIP_FIX_NO_NATIVE_FALLBACK") != NULL) {
    __atomic_fetch_add(&g_stat_mipfix_direct_skipped, 1ull, __ATOMIC_RELAXED);
    LOG("MIP direct scratch alloc failed (%lux%lu lv=%lu sl=%lu): skipped by XE_MIP_FIX_NO_NATIVE_FALLBACK",
        (unsigned long)w, (unsigned long)h, (unsigned long)levels, (unsigned long)slices);
    return;
  }
  __atomic_fetch_add(&g_stat_mipfix_direct_native_fallbacks, 1ull, __ATOMIC_RELAXED);
  LOG("MIP direct scratch alloc failed (%lux%lu lv=%lu sl=%lu): falling back to native generateMipmapsForTexture:",
      (unsigned long)w, (unsigned long)h, (unsigned long)levels, (unsigned long)slices);
  ((GM)g_gen_mip)(s, c, tex);
}
static void install_mipfix(void) {
  static int done;
  if (done) return;
  Class k = objc_getClass("MTLIGAccelBlitCommandEncoder");
  if (!k) return;
  if (!g_igblit) g_igblit = k;
  if (!g_sel_commandBuffer) g_sel_commandBuffer = sel_registerName("commandBuffer");
  g_mip_fix_off = getenv("XE_MIP_FIX_DISABLE") != NULL;
  SEL sg = sel_registerName("generateMipmapsForTexture:");
  Method gm = class_getInstanceMethod(k, sg);
  if (!gm) { done = 1; g_gen_mip = (IMP)1; return; }
  g_gen_mip = method_getImplementation(gm);
  if (!g_mip_fix_off) method_setImplementation(gm, (IMP)w_gen_mip);
  done = 1;
  LOG_VERBOSE("mipfix: %d off=%d", !!g_gen_mip, g_mip_fix_off);
}
static void install_fillfix(void) {
  if (getenv("XE_FILL_NATIVO")) { LOG("fillfix desligado (XE_FILL_NATIVO)"); g_fill = (IMP)1; return; }
  Class k = objc_getClass("MTLIGAccelBlitCommandEncoder"), io = objc_getClass("MTLIOAccelBlitCommandEncoder");
  g_sel_copyB2B = sel_registerName("copyFromBuffer:sourceOffset:toBuffer:destinationOffset:size:");
  g_sel_commandBuffer = sel_registerName("commandBuffer");
  g_sel_retainedReferences = sel_registerName("retainedReferences");
  Method cm = k ? class_getInstanceMethod(k, g_sel_copyB2B) : NULL;
  if (!cm) return;
  static int done; if (done) return; done = 1;
  g_igblit = k; g_b2b = method_getImplementation(cm);
  (void)troca_into(k, "fillBuffer:range:value:", (IMP)w_fill, &g_fill);
  if (io) (void)troca_into(io, "fillBuffer:range:pattern4:", (IMP)w_fill4, &g_fill4);
  g_copia_nativa = getenv("XE_COPIA_NATIVA") != NULL;
  method_setImplementation(cm, (IMP)w_b2b);
  LOG_VERBOSE("fillfix: fill=%d fill4=%d cópia2D->3D=%d", !!g_fill, !!g_fill4, !g_copia_nativa);
  if (!g_fill) g_fill = (IMP)1;   // sem o método: não tentar de novo
}

// Gen12 Compute ADDC subregister + serial disp#0 PIPE_CONTROL/HDC flush fixes (v29)
#include "xe_compute_fix.h"

static os_unfair_lock g_v24_inst_lock = OS_UNFAIR_LOCK_INIT;
static int g_v24_inst_done = 0;
static IMP g_io_initport = NULL;
static void v24_install_all_hooks(void) {
  install_crash();
  install_nocomp();
  install_pipelog();
  install_nocopyfix();
  install_fillfix();
  install_mipfix();
  int cf = install_computefix();
  int e = install_entries(), p = install_pd(), r = install_rhm();
  int cf_ok = (cf == XE_CFIX_STATE_INSTALLED_OK);
  int ok_all = (e && p && r && g_tex_dev && g_fill && g_gen_mip && cf_ok);
  const char* pn = getprogname();
  if (g_is_windowserver || g_xe_verbose || !ok_all) {
    LOG("v32-audit carregada em %s[%d]: entries=%d pd=%d rhm=%d mipfix=%d computefix_state=%d(uuid=%d) layout=%d textBounds=%d lab=%d",
        pn ? pn : "?", getpid(), e, p, r, !!g_gen_mip, cf, g_cfix_uuid_ok, g_layout_ok, g_drv_text_lo != 0, access(LAB_FLAG, F_OK) == 0);
  }
}
static id io_initport_wrapper(id self, SEL _cmd, unsigned int port) {
  os_unfair_lock_lock(&g_v24_inst_lock);
  if (!g_v24_inst_done && objc_getClass("MTLIGAccelDevice")) {
    Class iodev = objc_getClass("MTLIOAccelDevice");
    Method m = iodev ? class_getInstanceMethod(iodev, _cmd) : NULL;
    // R2-P1-X3: only restore g_io_initport if we are still the outermost IMP (never clobber v9depthfix/mtlinitfix).
    if (m && g_io_initport && method_getImplementation(m) == (IMP)io_initport_wrapper) {
      method_setImplementation(m, g_io_initport);
    }
    v24_install_all_hooks();
    g_v24_inst_done = 1;
  }
  os_unfair_lock_unlock(&g_v24_inst_lock);
  return ((id(*)(id, SEL, unsigned int))g_io_initport)(self, _cmd, port);
}
// fallback: só se algo não existia no constructor (não deveria acontecer: o Metal é carregado antes do driver)
static void* late(void* a) {
  int e = 0, p = 0, r = 0, cf = 0;
  for (int t = 0; t < 20000 && !(e && p && r && g_tex_dev && g_fill && g_gen_mip && cf); t++) {
    os_unfair_lock_lock(&g_v24_inst_lock);
    if (!e) e = install_entries(); if (!p) p = install_pd(); if (!r) r = install_rhm();
    if (!g_tex_dev && objc_getClass("MTLIGAccelDevice")) install_nocomp();
    if (!g_nc3 && objc_getClass("MTLIOAccelDevice")) install_nocopyfix();
    if (!g_fill && objc_getClass("MTLIGAccelBlitCommandEncoder")) install_fillfix();
    if (!g_gen_mip && objc_getClass("MTLIGAccelBlitCommandEncoder")) install_mipfix();
    if (!cf && objc_getClass("MTLIGComputePipelineState")) cf = install_computefix();
    os_unfair_lock_unlock(&g_v24_inst_lock);
    if (!(e && p && r && g_tex_dev && g_fill && g_gen_mip && cf)) usleep(500);
  }
  LOG("instalação tardia: entries=%d pd=%d rhm=%d mip=%d computefix=%d", e, p, r, !!g_gen_mip, cf);
  return NULL;
}

// ASUS 全屏视频绕过：仅在本机适配参数、启用文件及系统指纹均符合时执行。
#include "asus_gva_control.h"
#include <notify.h>
#define ASUS_GVA_FLAG "/Library/GPUBundles/asus-gva-native-v3.enabled"
static void asus_install_gva_policy(void) {
  if (strcmp(getprogname(), "WindowServer") || access(ASUS_GVA_FLAG, F_OK)) return;
  char boot[4096] = {0}; size_t size = sizeof(boot);
  if (sysctlbyname("kern.bootargs", boot, &size, NULL, 0) ||
      !strstr(boot, "-ngreenasuspanel") || !strstr(boot, "-ngreenasusd13tc")) {
    LOG("ASUS-GVA v3: ASUS boot identity absent; skipped"); return;
  }
  asus_gva_control control = {0};
  if (!asus_gva_locate(&control)) { LOG("ASUS-GVA v3: OS/native-code fingerprint mismatch; skipped"); return; }
  unsigned char original[8]; asus_gva_flags(&control, original);
  if (!asus_gva_disable_detachment(&control)) {
    asus_gva_restore_detachment(&control, original[0], original[5]);
    LOG("ASUS-GVA v3: postcondition failed; original policy requested"); return;
  }
  LOG("ASUS-GVA v3: layer detachment disabled disable=%u force=%u; normal Metal compositing retained", control.flags[0], control.flags[5]);
  // R3-P1-L4: unauthenticated global Darwin notification removed (previously allowed any
  // unprivileged local process to revert WindowServer's ASUS-GVA-v3 crash protection).
  (void)original;
}

__attribute__((constructor)) static void xedrv17_init(void) {
  g_xe_verbose = (getenv("XE_LOG") != NULL);
  const char* pn = getprogname();
  g_is_windowserver = (pn && strcmp(pn, "WindowServer") == 0);
#ifdef SO_PIPELOG
  install_pipelog(); return;
#endif
  asus_install_gva_policy();
  if (!objc_getClass("MTLIGAccelDevice")) {
    Class iodev = objc_getClass("MTLIOAccelDevice");
    Method m = iodev ? class_getInstanceMethod(iodev, sel_registerName("initWithAcceleratorPort:")) : NULL;
    if (m) {
      g_io_initport = method_getImplementation(m);
      __atomic_thread_fence(__ATOMIC_RELEASE);
      method_setImplementation(m, (IMP)io_initport_wrapper);
      return;
    }
  }
  install_crash();
  install_nocomp();
  install_pipelog();
  install_nocopyfix();
  install_fillfix();
  install_mipfix();
  int cf = install_computefix();
  int e = install_entries(), p = install_pd(), r = install_rhm();
  int cf_ok = (cf == XE_CFIX_STATE_INSTALLED_OK);
  int ok_all = (e && p && r && g_tex_dev && g_fill && g_gen_mip && cf_ok);
  if (g_is_windowserver || g_xe_verbose || !ok_all) {
    LOG("v32-audit carregada em %s[%d]: entries=%d pd=%d rhm=%d mipfix=%d computefix_state=%d(uuid=%d) layout=%d textBounds=%d lab=%d",
        pn ? pn : "?", getpid(), e, p, r, !!g_gen_mip, cf, g_cfix_uuid_ok, g_layout_ok, g_drv_text_lo != 0, access(LAB_FLAG, F_OK) == 0);
  }
  if (!ok_all && cf != XE_CFIX_STATE_UUID_MISMATCH && cf != XE_CFIX_STATE_ENV_DISABLED) { pthread_t th; if (pthread_create(&th, NULL, late, NULL) == 0) pthread_detach(th); }
}
