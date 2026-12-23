// xe_clvm_igc_plugin.cpp — Gen12 (Tiger Lake / Alder Lake / Raptor Lake) OpenCL CVMS Plugin
//
// Installed path expected by AppleIntelTGLGraphicsGLDriver::initCvms():
//   /Library/GPUBundles/XeOpenCL/libCLVMIGCPlugin.dylib
//
// Architecture:
//   1. Cleanly wraps Apple's stock `/System/Library/Frameworks/OpenCL.framework/Versions/A/Libraries/libCLVMIGCPlugin.dylib`
//      so all OpenCL C -> LLVM IR compilation (`cl2module`), archive linking, `IGILCallReplace`,
//      and `CFPropertyList` kernel metadata generation use Apple's native implementation with zero
//      private LLVM C++ ABI coupling.
//   2. Dynamically rebinds ONLY `_dlsym` in Apple's loaded `libCLVMIGCPlugin.dylib` Mach-O GOT
//      (no hardcoded offsets) so `loadIGC()`'s lookup of `"Create"` / `"Delete"` in
//      `/Library/GPUBundles/AppleIntelGraphicsShared.bundle/Contents/MacOS/libigc.dylib` routes
//      through our `xe_igc_Create` / `xe_igc_Delete`.
//   3. For Gen12 Intel device IDs (`0x9Axx8086`, `0x46xx8086`, `0xA7xx8086`, `0x4Cxx8086`, `0x49xx8086`),
//      substitutes a mutable copy of `cvmsKeys` with `0xff028086` for Apple's plugin switch table,
//      then inside `xe_igc_Create` constructs a clean Gen12 `STB_CreateArgs`:
//        - `PLATFORM_STR`: `eProductFamily = 0x21 (IGFX_TIGERLAKE_LP)`,
//          `eDisplayCoreFamily = 0x11 (IGFX_GEN12_CORE)`, `eRenderCoreFamily = 0x11 (IGFX_GEN12_CORE)`,
//          `usDeviceID = realPciDevId`, `usRevId`, `usDeviceID_PCH`, `usRevId_PCH`, `eGTType = 2 (GT2)`.
//        - Zero-initialized `SKU_FEATURE_TABLE` (full `0xbc` bytes; fixes Apple plugin's 4-byte stack OOB!).
//        - Zero-initialized `WA_TABLE` (`0xe8` bytes).
//        - Copied `GT_SYSTEM_INFO` (`0x6c6` bytes) from Apple's plugin.
//        - Clean `fOclDriverVersion = 0.0f` (fixes Apple plugin's uninitialized `+0x20` read!).
//   4. Wraps the returned `TC::CTranslationBlock*` in `XeTranslationBlockProxy` whose `Translate()`
//      invokes real TGL `libigc.dylib` translation and then applies `xe_ocl_patch_program_binary()`
//      (Gen12 `addc/subb` non-zero dst subregister carry fix) to every emitted OpenCL kernel binary.
//
// Env knobs:
//   XE_OPENCL_LOG=1           Verbose stderr diagnostic logging
//   XE_OPENCL_DISABLE_ADDC=1  Disable Gen12 ADDC/SUBB binary patcher (for A/B testing)

#include "xe_opencl_addc_fix.h"

#include <dlfcn.h>
#include <mach/mach.h>
#include <mach/vm_map.h>
#include <mach-o/dyld.h>
#include <mach-o/loader.h>
#include <mach-o/nlist.h>
#include <os/log.h>
#include <new>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

namespace {

static const char *kApplePluginPath =
    "/System/Library/Frameworks/OpenCL.framework/Versions/A/Libraries/libCLVMIGCPlugin.dylib";

static const uint32_t kAppleAcceptedDummyDevId = 0xff028086u;

// Verified against libigc.dylib SetWorkaroundTable (0xf9bfc) & GetVISAPlatform (0x137970):
static const uint32_t kIgfxTigerLakeLp   = 0x21u; // 33 -> InitTglLpHwWaTable, GENX_TGLLP
static const uint32_t kIgfxGen12Core     = 0x11u; // 17 -> IGFX_GEN12_CORE
static const uint32_t kGtTypeGt2         = 2u;

// Verified against CVMCompiler (0x100000e57..0x100000ed3):
struct CvmsBuildArg {
    void     *service;      // +0x00
    void    **inputs;       // +0x08
    size_t   *input_sizes;  // +0x10
    uint64_t  input_count;  // +0x18
    uint32_t  flags;        // +0x20
    uint32_t  _pad;         // +0x24
    void     *service_ctx;  // +0x28
    void     *output_ptr;   // +0x30
};

// Verified against libigc.dylib TC::CIGCTranslationBlock::Create (0x52c0) & Translate (0x5440):
struct PlatformStr {
    uint32_t eProductFamily;     // +0x00
    uint32_t ePCHProductFamily;  // +0x04
    uint32_t eDisplayCoreFamily; // +0x08
    uint32_t eRenderCoreFamily;  // +0x0c
    uint32_t ePlatformType;      // +0x10
    uint16_t usDeviceID;         // +0x14
    uint16_t usRevId;            // +0x16
    uint16_t usDeviceID_PCH;     // +0x18
    uint16_t usRevId_PCH;        // +0x1a
    uint32_t eGTType;            // +0x1c
};
static_assert(sizeof(PlatformStr) == 0x20, "PlatformStr must be 32 bytes");

struct StbCreateData {
    PlatformStr *pPlatform;          // +0x00
    void        *pSkuTable;          // +0x08 (0xbc bytes copied by TGL libigc.dylib)
    void        *pWaTable;           // +0x10 (0xe8 bytes)
    void        *pGtSysInfo;         // +0x18 (0x6c6 bytes copied by TGL libigc.dylib)
    float        fOclDriverVersion;  // +0x20
    uint32_t     _pad;               // +0x24
};

struct StbCreateArgs {
    uint32_t       TranslationCode;  // +0x00
    uint32_t       _pad;             // +0x04
    StbCreateData *pCreateData;      // +0x08
};

struct StbTranslateInputArgs {
    const char *pInput;              // +0x00
    uint32_t    InputSize;           // +0x08
    uint32_t    _pad0;
    const char *pOptions;            // +0x10
    uint32_t    OptionsSize;         // +0x18
    uint32_t    _pad1;
    const char *pInternalOptions;    // +0x20
    uint32_t    InternalOptionsSize; // +0x28
    uint32_t    _pad2;
    void       *pTracingOptions;     // +0x30
    uint32_t    TracingOptionsCount; // +0x38
    uint32_t    _pad3;
    void       *GTPinInput;          // +0x40
    uint64_t    _reserved[4];        // +0x48..+0x67
};

struct StbTranslateOutputArgs {
    char    *pOutput;                // +0x00
    uint32_t OutputSize;             // +0x08
    uint32_t _pad0;
    char    *pErrorString;           // +0x10
    uint32_t ErrorStringSize;        // +0x18
    uint32_t _pad1;
    char    *pDebugData;             // +0x20
    uint32_t DebugDataSize;          // +0x28
    uint32_t _pad2;
};
static_assert(sizeof(StbTranslateOutputArgs) == 0x30, "StbTranslateOutputArgs must be 0x30 bytes");

// Exact vtable match for TC::CIGCTranslationBlock (vptr @ 0xcf0da0):
//   +0x00 Translate
//   +0x08 FreeAllocations
//   +0x10 GetOpcodes
//   +0x18 GetOpcodesCount
//   +0x20 GetVersion
//   +0x28 ~D1 / +0x30 ~D0
class CTranslationBlockIface {
public:
    virtual bool Translate(const StbTranslateInputArgs *inArgs,
                           StbTranslateOutputArgs *outArgs) = 0;
    virtual bool FreeAllocations(StbTranslateOutputArgs *outArgs) = 0;
    virtual uint32_t GetOpcodes(void *pBuf, uint32_t size) = 0;
    virtual uint32_t GetOpcodesCount(uint32_t *pMax, uint32_t *pCount) = 0;
    virtual uint64_t GetVersion() const = 0;
    virtual ~CTranslationBlockIface() = default;
};

using FnInit  = void *(*)(void *);
using FnTerm  = void  (*)(void *);
using FnBuild = int   (*)(CvmsBuildArg *);
using FnDlsym = void *(*)(void *, const char *);
using FnIgcCreate = CTranslationBlockIface *(*)(const StbCreateArgs *);
using FnIgcDelete = void (*)(CTranslationBlockIface *);

static pthread_once_t g_init_once = PTHREAD_ONCE_INIT;
static pthread_mutex_t g_apple_plugin_mtx = PTHREAD_MUTEX_INITIALIZER; // R3-P1-O1
static void   *g_apple_handle = nullptr;
static FnInit  g_real_init    = nullptr;
static FnTerm  g_real_term    = nullptr;
static FnBuild g_real_build   = nullptr;
static FnDlsym g_real_dlsym   = nullptr;
static FnIgcCreate g_real_igc_create = nullptr;
static FnIgcDelete g_real_igc_delete = nullptr;

static int g_verbose = 0;
static int g_disable_addc = 0;
static int g_hook_installed = 0;

static uint64_t g_stat_builds = 0;
static uint64_t g_stat_gen12_translates = 0;
static uint64_t g_stat_kernels_scanned = 0;
static uint64_t g_stat_addc_patched = 0;
static uint64_t g_stat_addc_skipped = 0;

struct TlsBuildContext {
    int      active;
    uint32_t orig_dev_id;
    uint16_t rev_id;
    uint16_t pch_dev_id;
    uint16_t pch_rev_id;
};

static thread_local TlsBuildContext g_tls_ctx = {};

static uint16_t extract_intel_pci_dev_id(uint32_t devId) {
    uint16_t hi16 = (uint16_t)(devId >> 16);
    uint16_t lo16 = (uint16_t)(devId & 0xffffu);
    if (lo16 == 0x8086u) return hi16;
    // AppleIntelTGLGraphicsGLDriver / IOAccelDeviceGetConfig64 emits (devId << 16) | devId (e.g. 0x9a499a49).
    if (hi16 != 0u && hi16 == lo16) return hi16;
    if (hi16 == 0u) return lo16;
    return hi16;
}

static bool is_gen12_pci_id(uint16_t pci) {
    uint16_t hi = pci & 0xff00u;
    // TGL (0x9Axx), ADL (0x46xx), RPL (0xA7xx), RKL (0x4Cxx), DG1 (0x49xx)
    return (hi == 0x9a00u || hi == 0x4600u || hi == 0xa700u ||
            hi == 0x4c00u || hi == 0x4900u);
}

static bool is_gen12_intel_dev_id(uint32_t devId) {
    if (devId == 0u) return false;
    uint16_t hi16 = (uint16_t)(devId >> 16);
    uint16_t lo16 = (uint16_t)(devId & 0xffffu);
    // Only intercept Intel vendor (lo16==0x8086) or Apple's duplicated (id<<16)|id form.
    if (lo16 != 0x8086u && !(hi16 != 0u && hi16 == lo16)) return false;
    return is_gen12_pci_id(extract_intel_pci_dev_id(devId));
}

static bool is_apple_known_dev_id(uint32_t devId) {
    // devId == 0 is used for buildOp 0/1 (clCompileProgram / library link) which don't invoke IGC.
    if (devId == 0u) return true;
    // Stock libCLVMIGCPlugin strictly requires low16 == 0x8086 and Gen9/9.5 or Gen11 ICL PCI IDs.
    if ((devId & 0xffffu) != 0x8086u) return false;
    uint16_t pci = (uint16_t)(devId >> 16);
    uint16_t hi = pci & 0xff00u;
    return (hi == 0x3e00u || hi == 0x5900u || hi == 0x9b00u ||
            hi == 0x8a00u || pci == 0xd916u || pci == 0xff02u || pci == 0xff05u);
}

class XeTranslationBlockProxy final : public CTranslationBlockIface {
public:
    static constexpr uint64_t kMagic = 0x58454F434C544250ULL; // "XEOCLTBP"

    uint64_t magic_ = kMagic;
    CTranslationBlockIface *real_ = nullptr;
    FnIgcDelete deleter_ = nullptr;

    explicit XeTranslationBlockProxy(CTranslationBlockIface *real, FnIgcDelete deleter = nullptr)
        : real_(real), deleter_(deleter) {}

    bool Translate(const StbTranslateInputArgs *inArgs,
                   StbTranslateOutputArgs *outArgs) override {
        if (!real_) return false;
        bool ok = real_->Translate(inArgs, outArgs);
        __atomic_fetch_add(&g_stat_gen12_translates, 1, __ATOMIC_RELAXED);
        if (ok && outArgs && outArgs->pOutput && outArgs->OutputSize >= 0x1cu) {
            if (!g_disable_addc) {
                XeOclPatchStats st = {};
                xe_ocl_patch_program_binary(
                    reinterpret_cast<uint8_t *>(outArgs->pOutput),
                    static_cast<size_t>(outArgs->OutputSize),
                    &st, g_verbose);
                __atomic_fetch_add(&g_stat_kernels_scanned, st.kernels_scanned, __ATOMIC_RELAXED);
                __atomic_fetch_add(&g_stat_addc_patched, st.addc_patched, __ATOMIC_RELAXED);
                __atomic_fetch_add(&g_stat_addc_skipped, st.addc_skipped, __ATOMIC_RELAXED);
                if (g_verbose) {
                    fprintf(stderr,
                            "[xe-opencl] Translate ok: outSize=%u kernels=%u addcPatched=%u addcSkipped=%u\n",
                            outArgs->OutputSize, st.kernels_scanned, st.addc_patched, st.addc_skipped);
                }
            }
        } else if (g_verbose) {
            fprintf(stderr, "[xe-opencl] Translate failed: ok=%d errSize=%u err='%.*s'\n",
                    ok ? 1 : 0,
                    outArgs ? outArgs->ErrorStringSize : 0u,
                    (outArgs && outArgs->pErrorString) ? (int)outArgs->ErrorStringSize : 0,
                    (outArgs && outArgs->pErrorString) ? outArgs->pErrorString : "");
        }
        return ok;
    }

    bool FreeAllocations(StbTranslateOutputArgs *outArgs) override {
        return real_ ? real_->FreeAllocations(outArgs) : true;
    }

    uint32_t GetOpcodes(void *pBuf, uint32_t size) override {
        return real_ ? real_->GetOpcodes(pBuf, size) : 0u;
    }

    uint32_t GetOpcodesCount(uint32_t *pMax, uint32_t *pCount) override {
        return real_ ? real_->GetOpcodesCount(pMax, pCount) : 0u;
    }

    uint64_t GetVersion() const override {
        return real_ ? real_->GetVersion() : 0x3eeu;
    }

    ~XeTranslationBlockProxy() override {
        magic_ = 0;
        real_ = nullptr;
        deleter_ = nullptr;
    }
};

// Provenance registry: tracks every proxy created by xe_igc_Create() independently of
// TLS context or thread affinity (fixes O1 cross-thread / post-context / nested Delete).
struct XeProxyRegistry {
    pthread_mutex_t mtx = PTHREAD_MUTEX_INITIALIZER;
    XeTranslationBlockProxy **items = nullptr;
    size_t count = 0;
    size_t cap = 0;

    bool add(XeTranslationBlockProxy *p) {
        if (!p) return false;
        pthread_mutex_lock(&mtx);
        if (count == cap) {
            if (cap > (SIZE_MAX / 2u / sizeof(*items))) {
                pthread_mutex_unlock(&mtx);
                return false;
            }
            size_t ncap = cap ? cap * 2u : 16u;
            auto *ni = reinterpret_cast<XeTranslationBlockProxy **>(realloc(items, ncap * sizeof(*items)));
            if (!ni) {
                pthread_mutex_unlock(&mtx);
                return false;
            }
            items = ni;
            cap = ncap;
        }
        items[count++] = p;
        pthread_mutex_unlock(&mtx);
        return true;
    }

    XeTranslationBlockProxy *take(const void *ptr) {
        if (!ptr) return nullptr;
        pthread_mutex_lock(&mtx);
        for (size_t i = 0; i < count; ++i) {
            if (items[i] == ptr) {
                XeTranslationBlockProxy *found = items[i];
                items[i] = items[--count];
                pthread_mutex_unlock(&mtx);
                return found;
            }
        }
        pthread_mutex_unlock(&mtx);
        return nullptr;
    }
};
static XeProxyRegistry g_proxy_reg;

static CTranslationBlockIface *xe_igc_Create(const StbCreateArgs *inArgs) {
    FnIgcCreate realCreate = __atomic_load_n(&g_real_igc_create, __ATOMIC_ACQUIRE);
    if (!realCreate || !inArgs || !inArgs->pCreateData) return nullptr;
    if (!g_tls_ctx.active) {
        return realCreate(inArgs);
    }

    // Build a clean, bounds-safe Gen12 STB_CreateArgs for TGL libigc.dylib.
    PlatformStr plat = {};
    if (inArgs->pCreateData->pPlatform) {
        plat = *inArgs->pCreateData->pPlatform;
    }
    plat.eProductFamily     = kIgfxTigerLakeLp;
    plat.ePCHProductFamily  = 0u;
    plat.eDisplayCoreFamily = kIgfxGen12Core;
    plat.eRenderCoreFamily  = kIgfxGen12Core;
    plat.ePlatformType      = 0u;
    plat.usDeviceID         = extract_intel_pci_dev_id(g_tls_ctx.orig_dev_id);
    plat.usRevId            = g_tls_ctx.rev_id;
    plat.usDeviceID_PCH     = g_tls_ctx.pch_dev_id;
    plat.usRevId_PCH        = g_tls_ctx.pch_rev_id;
    plat.eGTType            = kGtTypeGt2;

    alignas(16) uint8_t skuTable[0x100];
    alignas(16) uint8_t waTable[0x100];
    alignas(16) uint8_t gtSysInfo[0x700];
    memset(skuTable, 0, sizeof(skuTable));
    memset(waTable, 0, sizeof(waTable));
    memset(gtSysInfo, 0, sizeof(gtSysInfo));

    if (inArgs->pCreateData->pGtSysInfo) {
        memcpy(gtSysInfo, inArgs->pCreateData->pGtSysInfo, 0x6c6u);
    }

    StbCreateData cleanData = {};
    cleanData.pPlatform         = &plat;
    cleanData.pSkuTable         = skuTable;
    cleanData.pWaTable          = waTable;
    cleanData.pGtSysInfo        = gtSysInfo;
    cleanData.fOclDriverVersion = 0.0f;

    StbCreateArgs cleanArgs = {};
    cleanArgs.TranslationCode = inArgs->TranslationCode;
    cleanArgs.pCreateData     = &cleanData;

    if (g_verbose) {
        fprintf(stderr,
                "[xe-opencl] Create(code=0x%x): origDev=0x%08x -> prod=0x%x core=0x%x pciDev=0x%04x rev=%u\n",
                cleanArgs.TranslationCode, g_tls_ctx.orig_dev_id,
                plat.eProductFamily, plat.eRenderCoreFamily,
                plat.usDeviceID, plat.usRevId);
    }

    CTranslationBlockIface *realTB = realCreate(&cleanArgs);
    if (!realTB) {
        if (g_verbose) {
            fprintf(stderr, "[xe-opencl] real libigc Create() returned NULL!\n");
        }
        return nullptr;
    }

    FnIgcDelete capturedDel = __atomic_load_n(&g_real_igc_delete, __ATOMIC_ACQUIRE);
    auto *proxy = new (std::nothrow) XeTranslationBlockProxy(realTB, capturedDel);
    if (!proxy || !g_proxy_reg.add(proxy)) {
        delete proxy;
        if (capturedDel) capturedDel(realTB);
        return nullptr;
    }
    return proxy;
}

static void xe_igc_Delete(CTranslationBlockIface *tb) {
    if (!tb) return;
    // Always verify object provenance regardless of g_tls_ctx.active or current thread.
    if (XeTranslationBlockProxy *proxy = g_proxy_reg.take(tb)) {
        if (proxy->magic_ == XeTranslationBlockProxy::kMagic) {
            CTranslationBlockIface *realTB = proxy->real_;
            FnIgcDelete delFn = proxy->deleter_ ? proxy->deleter_
                                                : __atomic_load_n(&g_real_igc_delete, __ATOMIC_ACQUIRE);
            delete proxy;
            if (realTB && delFn) {
                delFn(realTB);
            }
            return;
        }
    }
    FnIgcDelete delFn = __atomic_load_n(&g_real_igc_delete, __ATOMIC_ACQUIRE);
    if (delFn) {
        delFn(tb);
    }
}

static bool is_libigc_addr(void *addr) {
    Dl_info di = {};
    if (!addr || !dladdr(addr, &di) || !di.dli_fname) return false;
    const char *base = strrchr(di.dli_fname, '/');
    base = base ? (base + 1) : di.dli_fname;
    return strcmp(base, "libigc.dylib") == 0;
}

static void *xe_dlsym_hook(void *handle, const char *symbol) {
    FnDlsym fn = __atomic_load_n(&g_real_dlsym, __ATOMIC_ACQUIRE);
    if (!fn) fn = &dlsym;
    void *res = fn(handle, symbol);
    if (symbol && res && is_libigc_addr(res)) {
        if (strcmp(symbol, "Create") == 0) {
            __atomic_store_n(&g_real_igc_create, reinterpret_cast<FnIgcCreate>(res), __ATOMIC_RELEASE);
            if (g_verbose) {
                fprintf(stderr, "[xe-opencl] intercepted dlsym(\"Create\") -> %p\n", res);
            }
            return reinterpret_cast<void *>(&xe_igc_Create);
        }
        if (strcmp(symbol, "Delete") == 0) {
            __atomic_store_n(&g_real_igc_delete, reinterpret_cast<FnIgcDelete>(res), __ATOMIC_RELEASE);
            if (g_verbose) {
                fprintf(stderr, "[xe-opencl] intercepted dlsym(\"Delete\") -> %p\n", res);
            }
            return reinterpret_cast<void *>(&xe_igc_Delete);
        }
    }
    return res;
}

static bool rebind_symbol_in_image(const struct mach_header_64 *mh,
                                   intptr_t slide,
                                   const char *targetSym,
                                   void *replacement,
                                   void **outOriginal) {
    if (!mh || mh->magic != MH_MAGIC_64 || mh->sizeofcmds > (64u << 20)) return false;

    const struct segment_command_64 *linkedit_seg = nullptr;
    const struct symtab_command *symtab_cmd = nullptr;
    const struct dysymtab_command *dysymtab_cmd = nullptr;

    const uint8_t *cur = reinterpret_cast<const uint8_t *>(mh + 1);
    const uint8_t *lc_end = cur + mh->sizeofcmds;
    for (uint32_t i = 0; i < mh->ncmds; ++i) {
        if ((size_t)(lc_end - cur) < sizeof(struct load_command)) return false;
        const auto *lc = reinterpret_cast<const struct load_command *>(cur);
        if (lc->cmdsize < sizeof(struct load_command) || lc->cmdsize > (size_t)(lc_end - cur)) return false;
        if (lc->cmd == LC_SEGMENT_64 && lc->cmdsize >= sizeof(struct segment_command_64)) {
            const auto *seg = reinterpret_cast<const struct segment_command_64 *>(lc);
            if (strcmp(seg->segname, SEG_LINKEDIT) == 0) {
                linkedit_seg = seg;
            }
        } else if (lc->cmd == LC_SYMTAB && lc->cmdsize >= sizeof(struct symtab_command)) {
            symtab_cmd = reinterpret_cast<const struct symtab_command *>(lc);
        } else if (lc->cmd == LC_DYSYMTAB && lc->cmdsize >= sizeof(struct dysymtab_command)) {
            dysymtab_cmd = reinterpret_cast<const struct dysymtab_command *>(lc);
        }
        cur += lc->cmdsize;
    }

    if (!linkedit_seg || !symtab_cmd || !dysymtab_cmd) return false;
    if (linkedit_seg->vmsize < linkedit_seg->filesize) return false;
    if (symtab_cmd->stroff < linkedit_seg->fileoff ||
        symtab_cmd->symoff < linkedit_seg->fileoff ||
        dysymtab_cmd->indirectsymoff < linkedit_seg->fileoff) return false;
    if ((uint64_t)(symtab_cmd->stroff - linkedit_seg->fileoff) + symtab_cmd->strsize > linkedit_seg->filesize) return false;
    if ((uint64_t)(symtab_cmd->symoff - linkedit_seg->fileoff) + (uint64_t)symtab_cmd->nsyms * sizeof(struct nlist_64) > linkedit_seg->filesize) return false;
    if ((uint64_t)(dysymtab_cmd->indirectsymoff - linkedit_seg->fileoff) + (uint64_t)dysymtab_cmd->nindirectsyms * sizeof(uint32_t) > linkedit_seg->filesize) return false;

    uintptr_t linkedit_base = (uintptr_t)slide + (uintptr_t)linkedit_seg->vmaddr - (uintptr_t)linkedit_seg->fileoff;
    const auto *symtab = reinterpret_cast<const struct nlist_64 *>(linkedit_base + symtab_cmd->symoff);
    const char *strtab = reinterpret_cast<const char *>(linkedit_base + symtab_cmd->stroff);
    const auto *indirect_syms = reinterpret_cast<const uint32_t *>(linkedit_base + dysymtab_cmd->indirectsymoff);

    bool rebound = false;
    const size_t pageSz = (size_t)getpagesize();

    cur = reinterpret_cast<const uint8_t *>(mh + 1);
    for (uint32_t i = 0; i < mh->ncmds; ++i) {
        const auto *lc = reinterpret_cast<const struct load_command *>(cur);
        if (lc->cmd == LC_SEGMENT_64 && lc->cmdsize >= sizeof(struct segment_command_64)) {
            const auto *seg = reinterpret_cast<const struct segment_command_64 *>(lc);
            if (strcmp(seg->segname, SEG_DATA) == 0 || strcmp(seg->segname, "__DATA_CONST") == 0) {
                if ((uint64_t)seg->nsects * sizeof(struct section_64) > lc->cmdsize - sizeof(struct segment_command_64)) {
                    return false;
                }
                const auto *sects = reinterpret_cast<const struct section_64 *>(seg + 1);
                for (uint32_t s = 0; s < seg->nsects; ++s) {
                    uint32_t stype = sects[s].flags & SECTION_TYPE;
                    if (stype != S_NON_LAZY_SYMBOL_POINTERS && stype != S_LAZY_SYMBOL_POINTERS) {
                        continue;
                    }
                    uint32_t count = (uint32_t)(sects[s].size / sizeof(void *));
                    uint32_t baseIdx = sects[s].reserved1;
                    if (baseIdx > dysymtab_cmd->nindirectsyms || count > dysymtab_cmd->nindirectsyms - baseIdx) {
                        continue;
                    }
                    auto **ptrs = reinterpret_cast<void **>((uintptr_t)slide + (uintptr_t)sects[s].addr);

                    for (uint32_t j = 0; j < count; ++j) {
                        uint32_t symIdx = indirect_syms[baseIdx + j];
                        if (symIdx == INDIRECT_SYMBOL_ABS || symIdx == INDIRECT_SYMBOL_LOCAL ||
                            symIdx == (INDIRECT_SYMBOL_LOCAL | INDIRECT_SYMBOL_ABS)) {
                            continue;
                        }
                        if (symIdx >= symtab_cmd->nsyms) continue;
                        uint32_t strOff = symtab[symIdx].n_un.n_strx;
                        if (strOff >= symtab_cmd->strsize) continue;
                        if (strnlen(strtab + strOff, symtab_cmd->strsize - strOff) >= symtab_cmd->strsize - strOff) continue;
                        if (strcmp(strtab + strOff, targetSym) != 0) continue;

                        uintptr_t slotAddr = reinterpret_cast<uintptr_t>(&ptrs[j]);
                        uintptr_t pageAddr = slotAddr & ~(pageSz - 1u);
                        kern_return_t kr = vm_protect(
                            mach_task_self(), pageAddr, pageSz, FALSE,
                            VM_PROT_READ | VM_PROT_WRITE | VM_PROT_COPY);
                        if (kr != KERN_SUCCESS) {
                            kr = vm_protect(
                                mach_task_self(), pageAddr, pageSz, FALSE,
                                VM_PROT_READ | VM_PROT_WRITE);
                        }
                        if (kr != KERN_SUCCESS) {
                            os_log_error(OS_LOG_DEFAULT,
                                         "xe-opencl: vm_protect RW failed for %{public}s: kr=%d",
                                         targetSym, kr);
                            if (g_verbose) {
                                fprintf(stderr, "[xe-opencl] vm_protect RW failed for %s: kr=%d\n", targetSym, kr);
                            }
                            continue;
                        }

                        // Only capture original pointer from non-lazy slots; lazy slots may point to __stub_helper.
                        if (outOriginal && !*outOriginal && stype == S_NON_LAZY_SYMBOL_POINTERS) {
                            *outOriginal = ptrs[j];
                        }
                        ptrs[j] = replacement;

                        if (strcmp(seg->segname, "__DATA_CONST") == 0) {
                            kern_return_t rkr = vm_protect(mach_task_self(), pageAddr, pageSz, FALSE, VM_PROT_READ);
                            if (rkr != KERN_SUCCESS) {
                                os_log_error(OS_LOG_DEFAULT,
                                             "xe-opencl: vm_protect RO restore failed for %{public}s: kr=%d",
                                             targetSym, rkr);
                            }
                        }
                        rebound = true;
                    }
                }
            }
        }
        cur += lc->cmdsize;
    }

    return rebound;
}

static void init_apple_plugin_once() {
    const char *v = getenv("XE_OPENCL_LOG");
    g_verbose = (v && v[0] != '\0' && v[0] != '0') ? 1 : 0;
    const char *da = getenv("XE_OPENCL_DISABLE_ADDC");
    g_disable_addc = (da && da[0] != '\0' && da[0] != '0') ? 1 : 0;

    g_apple_handle = dlopen(kApplePluginPath, RTLD_LOCAL | RTLD_NOW);
    if (!g_apple_handle) {
        if (g_verbose) {
            fprintf(stderr, "[xe-opencl] dlopen(%s) failed: %s\n", kApplePluginPath, dlerror());
        }
        return;
    }

    g_real_init  = reinterpret_cast<FnInit>(dlsym(g_apple_handle, "cvmsPluginServiceInitialize"));
    g_real_term  = reinterpret_cast<FnTerm>(dlsym(g_apple_handle, "cvmsPluginServiceTerminate"));
    g_real_build = reinterpret_cast<FnBuild>(dlsym(g_apple_handle, "cvmsPluginElementBuild"));

    if (!g_real_build) {
        if (g_verbose) {
            fprintf(stderr, "[xe-opencl] failed to resolve cvmsPluginElementBuild\n");
        }
        return;
    }

    Dl_info dli = {};
    if (dladdr(reinterpret_cast<const void *>(g_real_build), &dli) && dli.dli_fbase) {
        const auto *targetMh = reinterpret_cast<const struct mach_header_64 *>(dli.dli_fbase);
        uint32_t n = _dyld_image_count();
        for (uint32_t i = 0; i < n; ++i) {
            if (_dyld_get_image_header(i) == reinterpret_cast<const struct mach_header *>(targetMh)) {
                intptr_t slide = _dyld_get_image_vmaddr_slide(i);
                void *origDlsym = nullptr;
                __atomic_store_n(&g_real_dlsym, &dlsym, __ATOMIC_RELEASE);
                if (rebind_symbol_in_image(targetMh, slide, "_dlsym",
                                           reinterpret_cast<void *>(&xe_dlsym_hook),
                                           &origDlsym)) {
                    if (origDlsym) __atomic_store_n(&g_real_dlsym, reinterpret_cast<FnDlsym>(origDlsym), __ATOMIC_RELEASE);
                    __atomic_store_n(&g_hook_installed, 1, __ATOMIC_RELEASE);
                    if (g_verbose) {
                        fprintf(stderr, "[xe-opencl] rebound _dlsym in stock libCLVMIGCPlugin (slide=0x%lx)\n",
                                (unsigned long)slide);
                    }
                } else {
                    os_log_error(OS_LOG_DEFAULT,
                                 "xe-opencl: failed to rebind _dlsym in stock libCLVMIGCPlugin");
                }
                break;
            }
        }
    }
}

static void ensure_initialized() {
    pthread_once(&g_init_once, init_apple_plugin_once);
}

} // namespace

extern "C" {

__attribute__((visibility("default")))
void xe_opencl_get_stats(uint64_t *builds, uint64_t *translates,
                         uint64_t *kernels_scanned, uint64_t *addc_patched,
                         uint64_t *addc_skipped, int *hook_ok) {
    ensure_initialized();
    if (builds)          *builds          = __atomic_load_n(&g_stat_builds, __ATOMIC_RELAXED);
    if (translates)      *translates      = __atomic_load_n(&g_stat_gen12_translates, __ATOMIC_RELAXED);
    if (kernels_scanned) *kernels_scanned = __atomic_load_n(&g_stat_kernels_scanned, __ATOMIC_RELAXED);
    if (addc_patched)    *addc_patched    = __atomic_load_n(&g_stat_addc_patched, __ATOMIC_RELAXED);
    if (addc_skipped)    *addc_skipped    = __atomic_load_n(&g_stat_addc_skipped, __ATOMIC_RELAXED);
    if (hook_ok)         *hook_ok         = g_hook_installed;
}

__attribute__((visibility("default")))
void *cvmsPluginServiceInitialize(void *arg) {
    ensure_initialized();
    if (g_real_init) {
        return g_real_init(arg);
    }
    return nullptr;
}

__attribute__((visibility("default")))
void cvmsPluginServiceTerminate(void *arg) {
    ensure_initialized();
    if (g_real_term) {
        g_real_term(arg);
    }
}

__attribute__((visibility("default")))
int cvmsPluginElementBuild(void *rawArg) {
    ensure_initialized();
    auto *arg = reinterpret_cast<CvmsBuildArg *>(rawArg);
    if (!g_real_build || !arg) {
        return -1;
    }

    __atomic_fetch_add(&g_stat_builds, 1, __ATOMIC_RELAXED);

    if (!arg->inputs || !arg->input_sizes || arg->input_count == 0 ||
        !arg->inputs[0] || arg->input_sizes[0] < 0x18u) {
        pthread_mutex_lock(&g_apple_plugin_mtx);
        int rc0 = g_real_build(arg);
        pthread_mutex_unlock(&g_apple_plugin_mtx);
        return rc0;
    }

    const auto *origKeys = reinterpret_cast<const uint8_t *>(arg->inputs[0]);
    const size_t keysSize = arg->input_sizes[0];
    uint32_t origDevId = xe_ocl_load_u32(origKeys + 0x08u);

    bool needGen12 = __atomic_load_n(&g_hook_installed, __ATOMIC_ACQUIRE) && is_gen12_intel_dev_id(origDevId);

    if (!needGen12) {
        pthread_mutex_lock(&g_apple_plugin_mtx);
        int rc0 = g_real_build(arg);
        pthread_mutex_unlock(&g_apple_plugin_mtx);
        return rc0;
    }

    if (g_verbose) {
        uint32_t buildOp = xe_ocl_load_u32(origKeys + 0x14u);
        fprintf(stderr, "[xe-opencl] cvmsPluginElementBuild: buildOp=%u origDevId=0x%08x keysSize=%zu\n",
                buildOp, origDevId, keysSize);
    }

    // Copy keys into a mutable buffer and substitute an Apple-accepted dummy device ID.
    uint8_t stackKeys[256];
    uint8_t *mutKeys = (keysSize <= sizeof(stackKeys)) ? stackKeys : reinterpret_cast<uint8_t *>(malloc(keysSize));
    if (!mutKeys) return -1;
    memcpy(mutKeys, origKeys, keysSize);
    xe_ocl_store_u32(mutKeys + 0x08u, kAppleAcceptedDummyDevId);

    // Copy inputs[] pointer array so we never mutate caller's array or shared-memory keys buffer.
    if (arg->input_count > (SIZE_MAX / sizeof(void *))) {
        if (mutKeys != stackKeys) free(mutKeys);
        return -1;
    }
    void *stackInputs[16];
    void **mutInputs = (arg->input_count <= 16u)
                           ? stackInputs
                           : reinterpret_cast<void **>(malloc((size_t)arg->input_count * sizeof(void *)));
    if (!mutInputs) {
        if (mutKeys != stackKeys) free(mutKeys);
        return -1;
    }
    memcpy(mutInputs, arg->inputs, (size_t)arg->input_count * sizeof(void *));
    mutInputs[0] = mutKeys;

    TlsBuildContext prevTls = g_tls_ctx;
    g_tls_ctx.active      = 1;
    g_tls_ctx.orig_dev_id = origDevId;
    g_tls_ctx.rev_id      = (uint16_t)(xe_ocl_load_u32(origKeys + 0x00u) & 0xffffu);
    g_tls_ctx.pch_rev_id  = (uint16_t)(xe_ocl_load_u32(origKeys + 0x04u) & 0xffffu);
    g_tls_ctx.pch_dev_id  = (uint16_t)(xe_ocl_load_u32(origKeys + 0x0cu) & 0xffffu);

    void **savedInputs = arg->inputs;
    arg->inputs = mutInputs;

    pthread_mutex_lock(&g_apple_plugin_mtx);
    int rc = g_real_build(arg);
    pthread_mutex_unlock(&g_apple_plugin_mtx);

    arg->inputs = savedInputs;
    g_tls_ctx = prevTls;

    if (mutInputs != stackInputs) free(mutInputs);
    if (mutKeys != stackKeys) free(mutKeys);
    return rc;
}

} // extern "C"
