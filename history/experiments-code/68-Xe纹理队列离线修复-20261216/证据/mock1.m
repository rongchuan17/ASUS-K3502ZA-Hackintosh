// libxedrv v25 (derived from v24) — injetado no driver Metal TGL 16.0.32 (LC_LOAD_DYLIB).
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
    g_logf = fopen(p, "a"); if (g_logf) setvbuf(g_logf, NULL, _IOLBF, 0);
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

// ---- campo de bits "misc" (union em 0xe0 no Tahoe, 0xd0 no antigo): {pos_antiga, larg_antiga, pos_nova, larg_nova} ----
static const struct { int op, ow, np, nw; } MISC[21] = {
  {0,1,0,2},{1,1,2,2},{2,1,4,1},{3,2,5,2},{5,1,7,1},{6,1,8,1},{7,1,9,1},{8,1,10,1},{9,1,11,1},{10,1,12,1},{11,1,13,1},
  {12,1,14,1},{13,1,15,1},{14,1,16,1},{15,8,17,8},{23,3,25,3},{26,1,28,1},{27,4,32,4},{31,1,36,1},{32,1,37,1},{33,1,38,1}};
static uint64_t misc_to_old(uint64_t n) {
  uint64_t o = 0;
  for (int i = 0; i < 21; i++) {
    uint64_t v = (n >> MISC[i].np) & ((1ULL << MISC[i].nw) - 1);
    o |= (v & ((1ULL << MISC[i].ow) - 1)) << MISC[i].op;
  }
  return o;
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
static __thread uint8_t* t_ring[RING]; static __thread unsigned t_pos;
static __thread uint64_t t_att[RING]; static __thread unsigned t_apos;
static IMP g_orig_pd, g_orig_att;

static void* pd_wrapper(id self, SEL _cmd) {
  void* real = ((void*(*)(id, SEL))g_orig_pd)(self, _cmd);
  if (!real || !g_layout_ok || !from_driver(__builtin_return_address(0))) return real;
  unsigned i = (t_pos++) & (RING - 1);
  if (!t_ring[i]) t_ring[i] = (uint8_t*)calloc(1, 0x400);
  uint8_t* p = t_ring[i];
  const uint8_t* n = (const uint8_t*)real;
  memcpy(p, n, PRIV_SZ);                          // 0x00..0xa8 iguais (até shaderValidation inclusive)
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
  if ((opt & ~0x3ffULL) || (opt & 15) > 1 || ((opt >> 4) & 15) > 2 || ((opt >> 8) & 3) > 2 || addr || dealloc || !len || len > UINT64_MAX - (page - 1)) {
    LOG("newBufferWithDescriptor: opções não suportadas (opt=0x%llx addr=%llx len=%llu)", opt, addr, len); return nil; }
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
  g_orig_initport = method_setImplementation(anchor, (IMP)initport_wrapper);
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
  g_orig_pd = method_setImplementation(mp, (IMP)pd_wrapper);
  g_orig_att = method_setImplementation(ma, (IMP)att_wrapper);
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
static void crash_handler(int sig, siginfo_t* si, void* uc_) {
  g_in_crash = 1;
  ucontext_t* uc = (ucontext_t*)uc_;
  if (uc && uc->uc_mcontext) {
    _STRUCT_X86_THREAD_STATE64* r = &uc->uc_mcontext->__ss;
    LOG("CRASH sinal=%d addr=%p rip=%p rdi=%p rsi=%p rdx=%p rcx=%p rax=%p rbx=%p", sig, si ? si->si_addr : NULL, (void*)r->__rip,
        (void*)r->__rdi, (void*)r->__rsi, (void*)r->__rdx, (void*)r->__rcx, (void*)r->__rax, (void*)r->__rbx);
    Dl_info di;
    if (dladdr((void*)r->__rip, &di)) LOG("CRASH rip em %s+0x%lx (%s)", di.dli_fname ? strrchr(di.dli_fname, '/') + 1 : "?",
        (unsigned long)(r->__rip - (uintptr_t)di.dli_fbase), di.dli_sname ? di.dli_sname : "?");
    // pilha a partir da falha: segue a cadeia de rbp (frames com frame pointer)
    uint64_t fp = r->__rbp;
    for (int i = 0; i < 32 && fp; i++) {
      uint64_t fr[2];
      if (!safe_read((void*)fp, fr, 16) || !fr[1]) break;
      if (dladdr((void*)fr[1], &di) && di.dli_fname)
        LOG("CRASH f%d %s+0x%lx %s", i, strrchr(di.dli_fname, '/') + 1, (unsigned long)(fr[1] - (uintptr_t)di.dli_fbase), di.dli_sname ? di.dli_sname : "?");
      else LOG("CRASH f%d %p", i, (void*)fr[1]);
      if (fr[0] <= fp) break;
      fp = fr[0];
    }
  }
  void* bt[48]; int n = backtrace(bt, 48);
  for (int i = 0; i < n; i++) {
    Dl_info di;
    if (dladdr(bt[i], &di) && di.dli_fname)
      LOG("CRASH #%d %s+0x%lx %s", i, strrchr(di.dli_fname, '/') + 1, (unsigned long)((uintptr_t)bt[i] - (uintptr_t)di.dli_fbase), di.dli_sname ? di.dli_sname : "?");
    else LOG("CRASH #%d %p", i, bt[i]);
  }
  signal(sig, SIG_DFL);
  if (sig == SIGABRT) raise(sig);   // nos outros, retornar refaz a instrução e o processo morre com o sinal original
}
// Only for signals the host process does not handle itself: runtimes such as the JVM use SIGSEGV/SIGBUS on purpose
// (safepoint polls, implicit null checks) and install their handlers before AppKit loads this driver. Replacing
// them turned those expected faults into crashes (IntelliJ "Bus error: 10", issue #20).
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
  long n = __sync_add_and_fetch(&g_s64_n, 1);
  if (!t || (gb & 0xffff)) {
    if (n <= 8) LOG("STENCIL64K %lux%lu fmt=%lu em 0x%llx: heap falhou (heap=%p tex=%p 0x%llx), mantida a original", (unsigned long)d.width,
        (unsigned long)d.height, (unsigned long)f, ga, h, t, gb);
    [t release]; [h release]; return r;
  }
  if (r && [r label]) [t setLabel:[r label]];
  [r release]; [h release];   // a textura mantém o heap vivo
  if (__builtin_expect(g_xe_verbose, 0) && (n <= 4 || (n & (n - 1)) == 0))
    LOG("STENCIL64K %lux%lu fmt=%lu estava em 0x%llx (não alinhado a 64 KB) -> heap próprio em 0x%llx (n=%ld)",
        (unsigned long)d.width, (unsigned long)d.height, (unsigned long)f, ga, gb, n);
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
  size_t bpr = np ? IOSurfaceGetBytesPerRowOfPlane(s, pl) : IOSurfaceGetBytesPerRow(s);
  if (__builtin_expect(bpr < 32768, 1) || d.textureType != MTLTextureType2D || d.mipmapLevelCount != 1 || d.sampleCount != 1) return nil;
  NSUInteger al = [dev minimumLinearTextureAlignmentForPixelFormat:d.pixelFormat];
  char* base = IOSurfaceGetBaseAddress(s);
  size_t off = np ? (size_t)((char*)IOSurfaceGetBaseAddressOfPlane(s, pl) - base) : 0;
  size_t len = (IOSurfaceGetAllocSize(s) + 4095) & ~(size_t)4095;
  if (!al || ((uintptr_t)base & 4095) || (bpr % al) || (off % al)) {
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
  long n = __sync_add_and_fetch(&g_wide_n, 1);
  if (__builtin_expect(g_xe_verbose, 0) && (n <= 8 || (n & (n - 1)) == 0))
    LOG("PITCH LARGO %lux%lu fmt=%lu plano=%lu bpr=%zu -> textura linear %p (n=%ld)", (unsigned long)d.width,
        (unsigned long)d.height, (unsigned long)d.pixelFormat, (unsigned long)pl, bpr, t, n);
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
static IMP troca(Class k, const char* sel, IMP nova) {
  Method m = k ? class_getInstanceMethod(k, sel_registerName(sel)) : NULL;
  if (!m) { LOG("sem %s", sel); return NULL; }
  return method_setImplementation(m, nova);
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
  g_tex_dev = troca(dev, "newTextureWithDescriptor:", (IMP)w_tex_dev);
  g_tex_dev_ios = troca(dev, "newTextureWithDescriptor:iosurface:plane:", (IMP)w_tex_dev_ios);
  g_tex_heap = troca(heap, "newTextureWithDescriptor:", (IMP)w_tex_heap);
  g_tex_heap_off = troca(heap, "newTextureWithDescriptor:atOffset:", (IMP)w_tex_heap_off);
  g_heap_size = troca(dev, "heapTextureSizeAndAlignWithDescriptor:", (IMP)w_heap_size);
  LOG_VERBOSE("sem compressão: dev=%d ios=%d heap=%d heapoff=%d heapsize=%d", !!g_tex_dev, !!g_tex_dev_ios, !!g_tex_heap, !!g_tex_heap_off, !!g_heap_size);
}


// v14 (20/10): registra criação de pipelines (render/compute) em _MTLDevice; grava TODAS as falhas com o erro do
// compilador e uma amostra dos sucessos (funções vertex/fragment, formatos de cor).
static IMP g_rp_err, g_rp_opt, g_rp_cb, g_rp_optcb, g_cp_err;
static long g_rp_ok, g_rp_fail;
static void rp_log(MTLRenderPipelineDescriptor* d, id r, NSError* e, const char* via) {
  if (__builtin_expect(r != nil && !g_xe_verbose, 1)) return;
  if (r) { long n = __sync_add_and_fetch(&g_rp_ok, 1); if (n > 6 && (n & (n - 1))) return; }
  else __sync_add_and_fetch(&g_rp_fail, 1);
  NSString* vf = d.vertexFunction.name, * ff = d.fragmentFunction.name;
  MTLPixelFormat c0 = d.colorAttachments[0].pixelFormat;
  LOG("PIPE %s %s vf=%s ff=%s cor0=%lu blend=%d ok=%ld falhas=%ld %s", via, r ? "ok" : "FALHOU", vf ? vf.UTF8String : "-",
      ff ? ff.UTF8String : "-", (unsigned long)c0, (int)d.colorAttachments[0].blendingEnabled, g_rp_ok, g_rp_fail,
      e ? [[e description] substringToIndex:MIN((NSUInteger)600, [[e description] length])].UTF8String : "");
}
static id w_rp_err(id s, SEL c, MTLRenderPipelineDescriptor* d, NSError** e) {
  NSError* le = nil; id r = ((id(*)(id, SEL, id, NSError**))g_rp_err)(s, c, d, &le); rp_log(d, r, le, "sync"); if (e) *e = le; return r; }
static id w_rp_opt(id s, SEL c, MTLRenderPipelineDescriptor* d, NSUInteger o, id* refl, NSError** e) {
  NSError* le = nil; id r = ((id(*)(id, SEL, id, NSUInteger, id*, NSError**))g_rp_opt)(s, c, d, o, refl, &le); rp_log(d, r, le, "sync-opt"); if (e) *e = le; return r; }
static void w_rp_cb(id s, SEL c, MTLRenderPipelineDescriptor* d, void (^h)(id, NSError*)) {
  MTLRenderPipelineDescriptor* dd = [d retain];
  void (^h2)(id, NSError*) = ^(id r, NSError* e) { rp_log(dd, r, e, "async"); [dd release]; if (h) h(r, e); };
  ((void(*)(id, SEL, id, id))g_rp_cb)(s, c, d, h2); }
static void w_rp_optcb(id s, SEL c, MTLRenderPipelineDescriptor* d, NSUInteger o, void (^h)(id, id, NSError*)) {
  MTLRenderPipelineDescriptor* dd = [d retain];
  void (^h2)(id, id, NSError*) = ^(id r, id refl, NSError* e) { rp_log(dd, r, e, "async-opt"); [dd release]; if (h) h(r, refl, e); };
  ((void(*)(id, SEL, id, NSUInteger, id))g_rp_optcb)(s, c, d, o, h2); }
static id w_cp_err(id s, SEL c, id fn, NSError** e) {
  NSError* le = nil; id r = ((id(*)(id, SEL, id, NSError**))g_cp_err)(s, c, fn, &le);
  if (!r) LOG("COMPUTE FALHOU fn=%s %s", [[fn name] UTF8String], le ? [[le description] UTF8String] : "");
  if (e) *e = le; return r; }
static void install_pipelog(void) {
  Class D = objc_getClass("_MTLDevice"); if (!D) { LOG("sem _MTLDevice"); return; }
  g_rp_err = troca(D, "newRenderPipelineStateWithDescriptor:error:", (IMP)w_rp_err);
  g_rp_opt = troca(D, "newRenderPipelineStateWithDescriptor:options:reflection:error:", (IMP)w_rp_opt);
  g_rp_cb = troca(D, "newRenderPipelineStateWithDescriptor:completionHandler:", (IMP)w_rp_cb);
  g_rp_optcb = troca(D, "newRenderPipelineStateWithDescriptor:options:completionHandler:", (IMP)w_rp_optcb);
  g_cp_err = troca(D, "newComputePipelineStateWithFunction:error:", (IMP)w_cp_err);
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
static id nc_copia(id dev, void* ptr, MTLTextureDescriptor* d, NSUInteger off, NSUInteger bpr) {
  MTLTextureDescriptor* c = [[d copy] autorelease]; c.storageMode = MTLStorageModeManaged;
  id<MTLTexture> t = [dev newTextureWithDescriptor:c];
  if (!t) return nil;
  [t replaceRegion:MTLRegionMake2D(0, 0, d.width, d.height) mipmapLevel:0 withBytes:(uint8_t*)ptr + off bytesPerRow:bpr];
  long n = __sync_add_and_fetch(&g_nc_n, 1);
  if (__builtin_expect(g_xe_verbose, 0) && (n <= 4 || (n & (n - 1)) == 0))
    LOG("NOCOPY textura %lux%lu fmt=%lu off=0x%lx bpr=%lu -> cópia alinhada (n=%ld)", (unsigned long)d.width,
        (unsigned long)d.height, (unsigned long)d.pixelFormat, (unsigned long)off, (unsigned long)bpr, n);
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
static id w_nc3(id s, SEL c, void* ptr, NSUInteger len, MTLTextureDescriptor* d, NSUInteger off, NSUInteger bpr) {
  if (nc_mip(d)) { id t = nc_copia_mip(s, ptr, d, off, bpr); if (t) return t; }
  if (nc_precisa(d, off)) { id t = nc_copia(s, ptr, d, off, bpr); if (t) return t; }
  return ((id(*)(id, SEL, void*, NSUInteger, id, NSUInteger, NSUInteger))g_nc3)(s, c, ptr, len, d, off, bpr);
}
static id w_nc4(id s, SEL c, void* ptr, NSUInteger len, id dealloc, MTLTextureDescriptor* d, NSUInteger off, NSUInteger bpr) {
  BOOL needMip = nc_mip(d);
  if (needMip || nc_precisa(d, off)) {
    id t = needMip ? nc_copia_mip(s, ptr, d, off, bpr) : nc_copia(s, ptr, d, off, bpr);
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
  g_nc3 = troca(k, "newTiledTextureWithBytesNoCopy:length:descriptor:offset:bytesPerRow:", (IMP)w_nc3);
  g_nc4 = troca(k, "newTiledTextureWithBytesNoCopy:length:deallocator:descriptor:offset:bytesPerRow:", (IMP)w_nc4);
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
#define XE_TMP_T0_DATA 65536u
#define XE_TMP_T1_DATA (512u << 10)
#define XE_TMP_T2_DATA (1u << 20)
#define XE_TMP_T0_SZ   (XE_TMP_T0_DATA + 128u)
#define XE_TMP_T1_SZ   (XE_TMP_T1_DATA + 128u)
#define XE_TMP_T2_SZ   (XE_TMP_T2_DATA + 128u)
#define XE_TMP_T0_CAP  4u
#define XE_TMP_T1_CAP  3u
#define XE_TMP_T2_CAP  3u
static IMP g_fill, g_fill4, g_b2b, g_gen_mip; static long g_fill_n;
static Class g_igblit;
static SEL g_sel_copyB2B, g_sel_commandBuffer;
static int g_mip_fix_off;
static uint64_t g_stat_mipfix_calls, g_stat_mipfix_levels, g_stat_mipfix_fallbacks;
static os_unfair_lock g_patm = OS_UNFAIR_LOCK_INIT;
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
  id<MTLBuffer> poolT1[XE_TMP_T1_CAP]; uint32_t poolT1N;
  id<MTLBuffer> poolT2[XE_TMP_T2_CAP]; uint32_t poolT2N;
} XeDevBlitCache;
static XeDevBlitCache g_dev_caches[XE_DEV_CACHE_MAX];
static uint64_t g_stat_pat_hits, g_stat_pat_misses, g_stat_pat_evicts, g_stat_pat_cached, g_stat_pat_transient_reuses;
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
static inline void xe_fill_pat4_words(id<MTLBuffer> b, uint32_t pat4, NSUInteger bytes) {
  NSUInteger words = (bytes + 3) / 4;
  NSUInteger maxWords = (XE_PAT_LEN + 64) / 4;
  if (words > maxWords) words = maxWords;
  uint32_t* p = (uint32_t*)b.contents;
  for (NSUInteger i = 0; i < words; i++) p[i] = pat4;
}
// Returns a +1 retained pattern buffer. If *outRecycleOnComplete is YES, caller MUST
// attach a command-buffer completion handler returning it to xe_pat_transient_put()
// (so the buffer is recycled only after GPU reads finish, bounding RSS flat!).
static id<MTLBuffer> xe_pattern_acquire(id<MTLDevice> dev, uint32_t pat4, NSUInteger needLen, BOOL canDeferRecycle, BOOL* outRecycleOnComplete) {
  if (outRecycleOnComplete) *outRecycleOnComplete = NO;
  if (!dev) return nil;
  if (__builtin_expect(pat4 == 0, 1)) {
    os_unfair_lock_lock(&g_patm);
    XeDevBlitCache* dc = xe_dev_cache_locked(dev);
    if (dc && dc->patZero) {
      id<MTLBuffer> b = [dc->patZero retain];
      os_unfair_lock_unlock(&g_patm);
      __atomic_fetch_add(&g_stat_pat_hits, 1ull, __ATOMIC_RELAXED);
      return b;
    }
    os_unfair_lock_unlock(&g_patm);
    id<MTLBuffer> fresh = [dev newBufferWithLength:XE_PAT_LEN + 64 options:MTLResourceStorageModeShared | MTLResourceCPUCacheModeWriteCombined];
    if (!fresh) return nil;
    memset(fresh.contents, 0, XE_PAT_LEN + 64);
    __atomic_fetch_add(&g_stat_pat_misses, 1ull, __ATOMIC_RELAXED);
    os_unfair_lock_lock(&g_patm);
    dc = xe_dev_cache_locked(dev);
    if (dc && !dc->patZero) dc->patZero = [fresh retain];
    os_unfair_lock_unlock(&g_patm);
    return fresh; // +1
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
    xe_fill_pat4_words(tb, pat4, fillBytes);
    if (outRecycleOnComplete) *outRecycleOnComplete = YES;
    return tb; // +1, caller recycles after GPU completion
  }

  id<MTLBuffer> fresh = [dev newBufferWithLength:XE_PAT_LEN + 64 options:MTLResourceStorageModeShared | MTLResourceCPUCacheModeWriteCombined];
  if (!fresh) return nil;
  xe_fill_pat4_words(fresh, pat4, XE_PAT_LEN + 64);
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
static BOOL xe_fill_as_copy(id enc, id<MTLBuffer> buf, NSRange r, uint32_t pat4) {
  if (!g_b2b || !buf || !r.length || !xe_is_igblit(enc)) return NO;
  id<MTLCommandBuffer> cb = (pat4 != 0 && g_sel_commandBuffer) ? ((id(*)(id, SEL))objc_msgSend)(enc, g_sel_commandBuffer) : nil;
  id<MTLDevice> dev = buf.device;
  BOOL recycleOnComplete = NO;
  id<MTLBuffer> p = xe_pattern_acquire(dev, pat4, r.length, cb != nil, &recycleOnComplete);
  if (!p) return NO;
  SEL cs = g_sel_copyB2B;
  for (NSUInteger off = 0; off < r.length; off += XE_PAT_LEN) {
    NSUInteger dst = r.location + off, n = MIN((NSUInteger)XE_PAT_LEN, r.length - off), so = (dst + 4) & 63;   // (so - dst) % 64 == 4
    ((void(*)(id, SEL, id, NSUInteger, id, NSUInteger, NSUInteger))g_b2b)(enc, cs, p, so, buf, dst, n);
  }
  if (recycleOnComplete && cb) {
    // Ownership of p (+1) transfers to completion handler -> returned to pool only after GPU finishes reading!
    [cb addCompletedHandler:^(id<MTLCommandBuffer> done) { (void)done; xe_pat_transient_put(dev, p); }];
  } else {
    [p release];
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
// Cópia ALINHADA buffer->buffer (caminho 2D) vira duas cópias desalinhadas (caminho 3D) por um buffer temporário.
// v22: 3-tier bounded pool (64 KiB / 512 KiB / 1 MiB, max ~4.75 MiB pooled/device vs 32 MiB in v21).
static int g_copia_nativa; static long g_b2b_n;
static inline void xe_tmp_track_inflight(NSUInteger sz, bool add) {
  if (add) {
    uint64_t cur = __atomic_add_fetch(&g_stat_tmp_inflight_bytes, (uint64_t)sz, __ATOMIC_RELAXED);
    uint64_t peak = __atomic_load_n(&g_stat_tmp_peak_inflight_bytes, __ATOMIC_RELAXED);
    while (cur > peak && !__atomic_compare_exchange_n(&g_stat_tmp_peak_inflight_bytes, &peak, cur, true, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {}
  } else {
    __atomic_sub_fetch(&g_stat_tmp_inflight_bytes, (uint64_t)sz, __ATOMIC_RELAXED);
  }
}
static id<MTLBuffer> xe_tmp_get(id<MTLDevice> dev, int tier, NSUInteger* outSz) {
  const NSUInteger sz = (tier == 0) ? XE_TMP_T0_SZ : (tier == 1 ? XE_TMP_T1_SZ : XE_TMP_T2_SZ);
  if (outSz) *outSz = sz;
  id<MTLBuffer> b = nil;
  os_unfair_lock_lock(&g_patm);
  XeDevBlitCache* dc = xe_dev_cache_locked(dev);
  if (dc) {
    if (tier == 0 && dc->poolT0N > 0) { b = dc->poolT0[--dc->poolT0N]; dc->poolT0[dc->poolT0N] = nil; }
    else if (tier == 1 && dc->poolT1N > 0) { b = dc->poolT1[--dc->poolT1N]; dc->poolT1[dc->poolT1N] = nil; }
    else if (tier == 2 && dc->poolT2N > 0) { b = dc->poolT2[--dc->poolT2N]; dc->poolT2[dc->poolT2N] = nil; }
  }
  os_unfair_lock_unlock(&g_patm);
  if (b) {
    __atomic_fetch_add(&g_stat_tmp_hits, 1ull, __ATOMIC_RELAXED);
    if (tier >= 0 && tier < 3) __atomic_fetch_add(&g_stat_tmp_tier_hits[tier], 1ull, __ATOMIC_RELAXED);
  } else {
    b = [dev newBufferWithLength:sz options:MTLResourceStorageModePrivate];
    if (b) {
      __atomic_fetch_add(&g_stat_tmp_misses, 1ull, __ATOMIC_RELAXED);
      if (tier >= 0 && tier < 3) __atomic_fetch_add(&g_stat_tmp_tier_misses[tier], 1ull, __ATOMIC_RELAXED);
    }
  }
  if (b) xe_tmp_track_inflight(sz, true);
  return b; // +1
}
static void xe_tmp_put(id<MTLDevice> dev, int tier, NSUInteger sz, id<MTLBuffer> b) {
  xe_tmp_track_inflight(sz, false);
  BOOL stored = NO;
  os_unfair_lock_lock(&g_patm);
  XeDevBlitCache* dc = xe_dev_cache_locked(dev);
  if (dc) {
    if (tier == 0 && dc->poolT0N < XE_TMP_T0_CAP) { dc->poolT0[dc->poolT0N++] = b; stored = YES; }
    else if (tier == 1 && dc->poolT1N < XE_TMP_T1_CAP) { dc->poolT1[dc->poolT1N++] = b; stored = YES; }
    else if (tier == 2 && dc->poolT2N < XE_TMP_T2_CAP) { dc->poolT2[dc->poolT2N++] = b; stored = YES; }
  }
  os_unfair_lock_unlock(&g_patm);
  if (!stored) [b release];
}
static void w_b2b(id s, SEL c, id<MTLBuffer> src, NSUInteger so, id<MTLBuffer> dst, NSUInteger dof, NSUInteger n) {
  typedef void (*CP)(id, SEL, id, NSUInteger, id, NSUInteger, NSUInteger);
  if (__builtin_expect(g_copia_nativa || !n || ((so - dof) & 63) || !src || !dst || !xe_is_igblit(s), 1)) {
    ((CP)g_b2b)(s, c, src, so, dst, dof, n); return;
  }
  id<MTLCommandBuffer> cb = ((id(*)(id, SEL))objc_msgSend)(s, g_sel_commandBuffer);
  id<MTLDevice> dev = dst.device;
  const int tier = (n <= XE_TMP_T0_DATA) ? 0 : (n <= XE_TMP_T1_DATA ? 1 : 2);
  const NSUInteger chunk = (tier == 0) ? n : (tier == 1 ? n : XE_TMP_T2_DATA);
  NSUInteger tmpSz = 0;
  id<MTLBuffer> tmp = cb ? xe_tmp_get(dev, tier, &tmpSz) : nil;
  if (!tmp) { ((CP)g_b2b)(s, c, src, so, dst, dof, n); return; }
  __atomic_fetch_add(&g_stat_b2b_aligned_calls, 1ull, __ATOMIC_RELAXED);
  __atomic_fetch_add(&g_stat_b2b_aligned_bytes, (uint64_t)n, __ATOMIC_RELAXED);
  for (NSUInteger off = 0; off < n; off += chunk) {
    NSUInteger k = MIN(chunk, n - off), t = (so + off + 4) & 63;
    ((CP)g_b2b)(s, c, src, so + off, tmp, t, k);
    ((CP)g_b2b)(s, c, tmp, t, dst, dof + off, k);
  }
  // Ownership of tmp (+1) transfers cleanly into xe_tmp_put (stored in pool or released outside lock).
  [cb addCompletedHandler:^(id<MTLCommandBuffer> done) { (void)done; xe_tmp_put(dev, tier, tmpSz, tmp); }];
  if (__builtin_expect(g_xe_verbose, 0)) {
    long q = __sync_add_and_fetch(&g_b2b_n, 1);
    if (q <= 3 || (q & (q - 1)) == 0) LOG("COPIA alinhada %lu bytes (%lu->%lu) -> 2 cópias pelo caminho 3D (tier=%d, n=%ld)", (unsigned long)n, (unsigned long)so, (unsigned long)dof, tier, q);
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
static void w_gen_mip(id s, SEL c, id<MTLTexture> tex) {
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
  Method cm = k ? class_getInstanceMethod(k, g_sel_copyB2B) : NULL;
  if (!cm) return;
  static int done; if (done) return; done = 1;
  g_igblit = k; g_b2b = method_getImplementation(cm);
  g_fill = troca(k, "fillBuffer:range:value:", (IMP)w_fill);
  if (io) g_fill4 = troca(io, "fillBuffer:range:pattern4:", (IMP)w_fill4);
  g_copia_nativa = getenv("XE_COPIA_NATIVA") != NULL;
  method_setImplementation(cm, (IMP)w_b2b);
  LOG_VERBOSE("fillfix: fill=%d fill4=%d cópia2D->3D=%d", !!g_fill, !!g_fill4, !g_copia_nativa);
  if (!g_fill) g_fill = (IMP)1;   // sem o método: não tentar de novo
}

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
  int e = install_entries(), p = install_pd(), r = install_rhm();
  int ok_all = (e && p && r && g_tex_dev && g_fill && g_gen_mip);
  const char* pn = getprogname();
  if (g_is_windowserver || g_xe_verbose || !ok_all) {
    LOG("v25-mipqueue carregada em %s[%d]: entries=%d pd=%d rhm=%d mipfix=%d layout=%d textBounds=%d lab=%d",
        pn ? pn : "?", getpid(), e, p, r, !!g_gen_mip, g_layout_ok, g_drv_text_lo != 0, access(LAB_FLAG, F_OK) == 0);
  }
}
static id io_initport_wrapper(id self, SEL _cmd, unsigned int port) {
  os_unfair_lock_lock(&g_v24_inst_lock);
  if (!g_v24_inst_done && objc_getClass("MTLIGAccelDevice")) {
    Class iodev = objc_getClass("MTLIOAccelDevice");
    Method m = iodev ? class_getInstanceMethod(iodev, _cmd) : NULL;
    if (m && g_io_initport) method_setImplementation(m, g_io_initport);
    v24_install_all_hooks();
    g_v24_inst_done = 1;
  }
  os_unfair_lock_unlock(&g_v24_inst_lock);
  return ((id(*)(id, SEL, unsigned int))g_io_initport)(self, _cmd, port);
}
// fallback: só se algo não existia no constructor (não deveria acontecer: o Metal é carregado antes do driver)
static void* late(void* a) {
  int e = 0, p = 0, r = 0;
  for (int t = 0; t < 20000 && !(e && p && r && g_tex_dev && g_fill && g_gen_mip); t++) {
    if (!e) e = install_entries(); if (!p) p = install_pd(); if (!r) r = install_rhm();
    if (!g_tex_dev && objc_getClass("MTLIGAccelDevice")) install_nocomp();
    if (!g_nc3 && objc_getClass("MTLIOAccelDevice")) install_nocopyfix();
    if (!g_fill && objc_getClass("MTLIGAccelBlitCommandEncoder")) install_fillfix();
    if (!g_gen_mip && objc_getClass("MTLIGAccelBlitCommandEncoder")) install_mipfix();
    if (!(e && p && r && g_tex_dev && g_fill && g_gen_mip)) usleep(500);
  }
  LOG("instalação tardia: entries=%d pd=%d rhm=%d mip=%d", e, p, r, !!g_gen_mip);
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
  // 提供当前会话内的恢复入口，不暂停桌面服务，不需要外部任务权限。
  int token = 0; unsigned char old_disable = original[0], old_force = original[5];
  int error = notify_register_dispatch("local.asus.gva.policy.restore.v3", &token,
    dispatch_get_main_queue(), ^(int unused) {
      (void)unused;
      int ok = asus_gva_restore_detachment(&control, old_disable, old_force);
      LOG("ASUS-GVA v3: native policy restore requested result=%d disable=%u force=%u", ok, control.flags[0], control.flags[5]);
    });
  if (error) LOG("ASUS-GVA v3: live restore notification unavailable status=%d", error);
}

static void xedrv17_init(void) {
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
      g_io_initport = method_setImplementation(m, (IMP)io_initport_wrapper);
      return;
    }
  }
  install_crash();
  install_nocomp();
  install_pipelog();
  install_nocopyfix();
  install_fillfix();
  install_mipfix();
  int e = install_entries(), p = install_pd(), r = install_rhm();
  int ok_all = (e && p && r && g_tex_dev && g_fill && g_gen_mip);
  if (g_is_windowserver || g_xe_verbose || !ok_all) {
    LOG("v25-mipqueue carregada em %s[%d]: entries=%d pd=%d rhm=%d mipfix=%d layout=%d textBounds=%d lab=%d",
        pn ? pn : "?", getpid(), e, p, r, !!g_gen_mip, g_layout_ok, g_drv_text_lo != 0, access(LAB_FLAG, F_OK) == 0);
  }
  if (!ok_all) { pthread_t th; pthread_create(&th, NULL, late, NULL); pthread_detach(th); }
}

#include <assert.h>
#include <unistd.h>
static dispatch_semaphore_t entered,go;
static int calls,waits,freed,fallback,generated;
@interface Fake : NSObject {
 @public int mode,creates; BOOL waited; Fake *dev;
}
@end
static void generate(id obj,SEL sel,id t){__atomic_add_fetch(&generated,1,__ATOMIC_RELAXED);}
@implementation Fake
-(id)newCommandQueue{
 __atomic_add_fetch(&creates,1,__ATOMIC_RELAXED);
 if(mode==1){dispatch_semaphore_signal(entered);dispatch_semaphore_wait(go,DISPATCH_TIME_FOREVER);}
 if(mode==2)return nil;
 Fake *q=[Fake new];q->dev=self;return q;
}
-(id)newTextureWithDescriptor:(MTLTextureDescriptor*)d{
 if(d.storageMode==MTLStorageModePrivate)return nil;
 Fake *t=[Fake new];t->dev=self;return t;
}
-(id)device{return dev;}
-(NSUInteger)width{return dev->mode==6?3:4;}
-(NSUInteger)height{return 8;}
-(NSUInteger)mipmapLevelCount{return 3;}
-(NSUInteger)sampleCount{return 1;}
-(NSUInteger)arrayLength{return 1;}
-(MTLTextureType)textureType{return MTLTextureType2D;}
-(MTLPixelFormat)pixelFormat{return MTLPixelFormatRGBA8Unorm;}
-(void)replaceRegion:(MTLRegion)r mipmapLevel:(NSUInteger)m withBytes:(void*)p bytesPerRow:(NSUInteger)b{assert(p&&b==16);}
-(id)commandBuffer{Fake *cb=[[Fake new] autorelease];cb->dev=dev;return cb;}
-(id)blitCommandEncoder{return self;}
-(void)generateMipmapsForTexture:(id)t{
 if(dev->mode>=5)w_gen_mip(self,_cmd,t);
}
-(void)endEncoding{}
-(void)commit{__atomic_add_fetch(&calls,1,__ATOMIC_RELAXED);}
-(void)waitUntilCompleted{waited=YES;__atomic_add_fetch(&waits,1,__ATOMIC_RELAXED);}
-(MTLCommandBufferStatus)status{assert(waited);return dev->mode==3?MTLCommandBufferStatusError:MTLCommandBufferStatusCompleted;}
-(NSError*)error{assert(waited);return dev->mode==4?[NSError errorWithDomain:@"mock" code:1 userInfo:nil]:nil;}
@end
static id orig(id s,SEL c,void *ptr,NSUInteger len,id block,id d,NSUInteger off,NSUInteger bpr){
 ++fallback;((void(^)(void*,NSUInteger))block)(ptr,len);return nil;
}
static int fallback3;
static id orig3(id s,SEL c,void *ptr,NSUInteger len,id d,NSUInteger off,NSUInteger bpr){
 __atomic_add_fetch(&fallback3,1,__ATOMIC_RELAXED);return nil;
}
static char data[128];
static MTLTextureDescriptor *desc(void){
 MTLTextureDescriptor *d=[[MTLTextureDescriptor new] autorelease];d.width=4;d.height=8;d.mipmapLevelCount=3;d.textureType=MTLTextureType2D;d.pixelFormat=MTLPixelFormatRGBA8Unorm;return d;
}
static id copyMip(Fake *dev){return nc_copia_mip(dev,data,desc(),0,16);}
int main(void){@autoreleasepool{
 g_nc4=(IMP)orig;g_gen_mip=(IMP)generate;g_igblit=[Fake class];
 for(int i=0;i<=6;i++){
  if(i==1)continue;
  Fake *dev=[Fake new];dev->mode=i;
  int f=freed,b=fallback;
  id t=w_nc4(dev,NULL,data,sizeof(data),^(void *p,NSUInteger len){assert(p==data&&len==128);++freed;},desc(),0,16);
  BOOL rejected=i==2 || (FIX && i>=3);
  assert((t==nil)==rejected && fallback==b+rejected);
  if(t)assert(freed==f);
  [t release];assert(freed==f+1);
  if(i==2){dev->mode=0;id retry=copyMip(dev);assert(retry && dev->creates==2);[retry release];}
  [dev release];
 }
 assert(generated==1 && g_stat_mipfix_fallbacks==2);
 Fake *warm=[Fake new],*slow=[Fake new],*many=[Fake new];
 [copyMip(warm) release];slow->mode=1;
 entered=dispatch_semaphore_create(0);go=dispatch_semaphore_create(0);
 dispatch_group_t group=dispatch_group_create();
 dispatch_queue_t queue=dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0);
 dispatch_group_async(group,queue,^{@autoreleasepool{[copyMip(slow) release];}});
 assert(!dispatch_semaphore_wait(entered,dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC)));
 dispatch_semaphore_t done=dispatch_semaphore_create(0);
 dispatch_group_async(group,queue,^{@autoreleasepool{[copyMip(warm) release];dispatch_semaphore_signal(done);}});
 long blocked=dispatch_semaphore_wait(done,dispatch_time(DISPATCH_TIME_NOW,150*NSEC_PER_MSEC));
 dispatch_semaphore_signal(go);
 assert(!dispatch_group_wait(group,dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC)));
 assert(!!blocked==!FIX);
 dispatch_apply(2000,queue,^(size_t j){@autoreleasepool{id t=copyMip(many);assert(t);[t release];}});
 assert(many->creates==1 && warm->creates==1 && slow->creates==1 && waits==calls && waits==2009);
 printf("fix=%d blocked=%d fallbacks=%d releases=%d waits=%d queue creations for 2000=%d PASS\n",FIX,!!blocked,fallback,freed,waits,many->creates);
 g_nc3=(IMP)orig3;
 Fake *failed=[Fake new];failed->mode=5;
 dispatch_apply(1000,queue,^(size_t j){@autoreleasepool{
  id tex=w_nc3(j%2?failed:many,NULL,data,sizeof(data),desc(),0,16);
  assert((tex==nil)==(FIX && j%2));[tex release];
#if FIX
  assert(xe_mip_owner==NULL);
#endif
 }});
 assert(fallback3==500*FIX && failed->creates==1 && waits==calls && waits==3009);
 printf("mixed direct fallback=%d waits=%d PASS\n",fallback3,waits);
 [failed release];
 [warm release];[slow release];[many release];
}return 0;}
