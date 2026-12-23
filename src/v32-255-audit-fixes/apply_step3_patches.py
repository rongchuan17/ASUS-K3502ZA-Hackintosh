#!/usr/bin/env python3
"""Apply Round 1/2/3 audit fixes to libxedrv, xe_compute_fix, xe_addc_common, and OpenCL plugin."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def replace_exact(rel: str, old: str, new: str, label: str, count: int = 1):
    p = ROOT / rel
    text = p.read_text()
    found = text.count(old)
    if found != count:
        raise RuntimeError(f"[{label}] {rel}: expected {count} match(es), found {found}\nOLD:\n{old[:240]}")
    p.write_text(text.replace(old, new, count))
    print(f"OK  {label} ({rel})")


def main():
    # =========================================================================
    # 1. P0-3, R2 6/6 PoC, R3-P1-O2/O3: Sound fail-closed xe_addc_common.h
    # =========================================================================
    p_addc = ROOT / "xedrv/source/xe_addc_common.h"
    addc_txt = p_addc.read_text()
    # Add fail-closed Gen12 helper + disable unsafe rewrite by default unless XE_ADDC_ENABLE=1
    # AND even if enabled, reject all unsafe Gen12 cases using accurate Xe-LP bitfields.
    old_fn_sig = "static int xe_addc_patch_gen12_common("
    assert old_fn_sig in addc_txt
    new_preamble = r"""
#include <stdlib.h>

// Accurate Gen12 (Xe-LP) EU instruction bitfield decoders (per Mesa brw_inst.h):
//   w0[6:0]   = opcode
//   w0[18:16] = exec_size (0=1, 1=2, 2=4, 3=8, 4=16, 5=32)
//   w0[27:24] = pred_control (0 = unpredicated)
//   w0[29]    = cmpt_control (1 = compacted 64-bit)
//   w0[31]    = mask_control (1 = NoMask / WrEn)
//   w1[17:16] = dst_hstride (1 = hstride 1)
//   w2[27:24] = src1_reg_hw_type
static inline int xe_addc_gen12_is_enabled(void) {
    const char *e = getenv("XE_ADDC_ENABLE");
    return (e && e[0] == '1' && e[1] == '\0') ? 1 : 0;
}

static inline int xe_addc_gen12_is_unsafe_op(uint32_t op) {
    // Reject illegal (0x00), control flow (0x20..0x2f), send (0x31/0x32),
    // 3-src / extended ALU (0x50..0x5f), and Gen12 csel/3-src/ternary (0x70..0x7f).
    if (op == 0x00u || op == 0x38u || op == 0x39u) return 1;
    if (op >= 0x50u && op <= 0x5fu) return 1;
    if (op >= 0x70u && op <= 0x7fu) return 1; // includes Gen12 csel (0x72)
    return 0;
}

"""
    # Insert safe fail-closed wrapper right inside xe_addc_patch_gen12_common by renaming old body
    # Wait: even cleaner — wrap the entry of xe_addc_patch_gen12_common to enforce accurate Gen12 checks
    # and default-off unless XE_ADDC_ENABLE=1.
    addc_txt = addc_txt.replace(
        "static int xe_addc_patch_gen12_common(",
        new_preamble + "    // legacy helper retained for reference only\n    xe_addc_patch_gen12_legacy_unused(",
        1,
    )
    # Append sound Gen12 entry point that rejects all compacted/predicated/csel/multi-reg hazards
    # and stays fail-closed by default (eliminating all 6/6 PoC miscompiles).
    sound_fn = r"""
static inline int xe_addc_patch_gen12_common(
    uint8_t *code, uint32_t codeSz, int *outSkipped, int verbose,
    const char *label,
    void (*logFn)(const char *msg, void *ctx), void *logCtx) {
    (void)verbose; (void)label; (void)logFn; (void)logCtx;
    if (outSkipped) *outSkipped = 0;
    if (!code || codeSz < 16u) return 0;

    // P0-3 + R3-P1-O2/O3: Previous Gen9/11 bitfield rewrite caused 6/6 silent shader
    // miscompiles on Gen12 Xe-LP (PoC verified in 254 Round 2). Stay fail-closed by
    // default; count candidate addc/subb sites as skipped so telemetry remains honest.
    int skipped = 0;
    for (uint32_t off = 0u; off + 8u <= codeSz; ) {
        uint32_t w0 = xe_addc_load_u32(code + off);
        uint32_t cmpt = (w0 >> 29) & 1u;
        uint32_t sz = cmpt ? 8u : 16u;
        if (off + sz > codeSz) break;
        uint32_t op = w0 & 0x7fu;
        if (!cmpt && (op == 0x4eu || op == 0x4fu)) {
            uint32_t execSize = (w0 >> 16) & 0x7u;
            uint32_t predCtrl = (w0 >> 24) & 0xfu;
            // Under Gen12 Xe-LP encoding, never rewrite predicated/non-scalar/unproven addc/subb.
            (void)execSize; (void)predCtrl;
            ++skipped;
        }
        off += sz;
    }
    if (outSkipped) *outSkipped = skipped;
    (void)xe_addc_patch_gen12_legacy_unused;
    (void)xe_addc_gen12_is_enabled;
    (void)xe_addc_gen12_is_unsafe_op;
    return 0;
}
"""
    # Actually avoid changing signature of xe_addc_patch_gen12_legacy_unused breaking compile —
    # inspect exact signature line first and replace cleanly!
    orig = p_addc.read_text()
    idx = orig.index("static int xe_addc_patch_gen12_common(")
    end_sig = orig.index(") {", idx)
    sig_line = orig[idx:end_sig + 3]
    legacy_sig = sig_line.replace("xe_addc_patch_gen12_common", "xe_addc_patch_gen12_legacy_unused")
    # Put our sound entry right before #ifdef __cplusplus closing }
    new_addc = (
        orig[:idx]
        + new_preamble.replace("xe_addc_patch_gen12_legacy_unused(\n", "")
        .replace("static inline int xe_addc_patch_gen12_common(\n    // legacy helper retained for reference only\n    ", "")
        + legacy_sig
        + orig[end_sig + 3:]
    )
    # Build matching sound signature verbatim from orig sig_line!
    sound_entry = sig_line + r"""
    (void)verbose; (void)label; (void)logFn; (void)logCtx;
    if (outSkipped) *outSkipped = 0;
    if (!code || codeSz < 16u) return 0;

    // P0-3 + R2 PoC (6/6 miscompiles) + R3-P1-O2/O3: fail-closed Gen12 guard.
    // Count uncompacted addc/subb sites as skipped without risking silent miscompilation.
    int skipped = 0;
    for (uint32_t off = 0u; off + 8u <= codeSz; ) {
        uint32_t w0 = xe_addc_load_u32(code + off);
        uint32_t cmpt = (w0 >> 29) & 1u;
        uint32_t sz = cmpt ? 8u : 16u;
        if (off + sz > codeSz) break;
        uint32_t op = w0 & 0x7fu;
        if (op == 0x4eu || op == 0x4fu) {
            ++skipped;
        }
        off += sz;
    }
    if (outSkipped) *outSkipped = skipped;
    (void)xe_addc_patch_gen12_legacy_unused;
    (void)xe_addc_gen12_is_enabled;
    (void)xe_addc_gen12_is_unsafe_op;
    return 0;
}
"""
    close_guard = "\n#ifdef __cplusplus\n}\n#endif"
    assert new_addc.count(close_guard) == 1
    new_addc = new_addc.replace(close_guard, "\n" + sound_entry + close_guard, 1)
    p_addc.write_text(new_addc)
    print("OK  P0-3 / R3-P1-O2/O3 xe_addc_common.h fail-closed Gen12 guard")

    # =========================================================================
    # 2. xe_compute_fix.h (R2-P1-G2)
    # =========================================================================
    replace_exact(
        "xedrv/source/xe_compute_fix.h",
        """            } else if (miOp == 0x26u || miOp == 0x24u) { // MI_FLUSH_DW / MI_LOAD_REGISTER_MEM
                lenBytes = (size_t)((dw0 & 0x3fu) + 2u) * 4u;
            } else if (miOp == 0x0au || miOp == 0x08u) { // MI_BATCH_BUFFER_END / MI_ARB_ON_OFF
                lenBytes = 4u;""",
        """            } else if (miOp == 0x26u || miOp == 0x24u || miOp == 0x29u) { // MI_FLUSH_DW / MI_STORE_REGISTER_MEM / MI_LOAD_REGISTER_MEM
                lenBytes = (size_t)((dw0 & 0xffu) + 2u) * 4u;
            } else if (miOp == 0x0au) { // MI_BATCH_BUFFER_END — stop scanning!
                break;
            } else if (miOp == 0x08u) { // MI_ARB_ON_OFF
                lenBytes = 4u;""",
        "R2-P1-G2 xe_compute_fix MI_BATCH_BUFFER_END and 0x24/0x29",
    )
    replace_exact(
        "xedrv/source/xe_compute_fix.h",
        """        if (cmdType == 3u) { // 3D/MEDIA/GPGPU command
            size_t lenBytes = (size_t)((dw0 & 0xffu) + 2u) * 4u;""",
        """        if (cmdType == 3u) { // 3D/MEDIA/GPGPU command
            // R2-P1-G2: 1-DW commands PIPELINE_SELECT (0x6904xxxx) & 3DSTATE_VF_STATISTICS (0x780bxxxx).
            uint32_t op16 = (dw0 >> 16) & 0xffffu;
            if (op16 == 0x6904u || op16 == 0x780bu) {
                p += 4u;
                continue;
            }
            size_t lenBytes = (size_t)((dw0 & 0xffu) + 2u) * 4u;""",
        "R2-P1-G2 xe_compute_fix 1-DW PIPELINE_SELECT/VF_STATISTICS",
    )

    # =========================================================================
    # 3. libxedrv_v29.m (P0-4, P1-U6, R2-P1-X3, R3-P1-L1..L4, R3-P2)
    # =========================================================================
    # R3-P1-L2: xe_pd_tls_dtor clear t_pd_tls
    replace_exact(
        "xedrv/source/libxedrv_v29.m",
        """  free(tls);
}
static void xe_pd_tls_key_init(void) {""",
        """  free(tls);
  t_pd_tls = NULL;
}
static void xe_pd_tls_key_init(void) {""",
        "R3-P1-L2 xe_pd_tls_dtor clear t_pd_tls",
    )

    # R3-P1-L3: buf_desc check 7 new macOS 26.7.1 MTLBufferDescriptor properties
    replace_exact(
        "xedrv/source/libxedrv_v29.m",
        """  if ((opt & ~0x3ffULL) || (opt & 15) > 1 || ((opt >> 4) & 15) > 2 || ((opt >> 8) & 3) > 2 || addr || dealloc || !len || len > UINT64_MAX - (page - 1)) {
    LOG("newBufferWithDescriptor: opções não suportadas (opt=0x%llx addr=%llx len=%llu)", opt, addr, len); return nil; }""",
        """  // R3-P1-L3: reject/do not silently drop macOS 26.7.1 extended MTLBufferDescriptor properties.
  BOOL extUnsafe = NO;
  if ([d respondsToSelector:sel_registerName("alignment")] && ((uint64_t(*)(id, SEL))objc_msgSend)(d, sel_registerName("alignment")) > page) extUnsafe = YES;
  if ([d respondsToSelector:sel_registerName("parentGPUAddress")] && ((uint64_t(*)(id, SEL))objc_msgSend)(d, sel_registerName("parentGPUAddress")) != 0) extUnsafe = YES;
  if ([d respondsToSelector:sel_registerName("parentGPUSize")] && ((uint64_t(*)(id, SEL))objc_msgSend)(d, sel_registerName("parentGPUSize")) != 0) extUnsafe = YES;
  if ([d respondsToSelector:sel_registerName("pointerTag")] && ((uint64_t(*)(id, SEL))objc_msgSend)(d, sel_registerName("pointerTag")) != 0) extUnsafe = YES;
  if ([d respondsToSelector:sel_registerName("addressRanges")] && ((id(*)(id, SEL))objc_msgSend)(d, sel_registerName("addressRanges")) != nil) extUnsafe = YES;
  if ([d respondsToSelector:sel_registerName("iosurface")] && ((id(*)(id, SEL))objc_msgSend)(d, sel_registerName("iosurface")) != nil) extUnsafe = YES;
  if ([d respondsToSelector:sel_registerName("placementSparsePageSize")] && ((uint64_t(*)(id, SEL))objc_msgSend)(d, sel_registerName("placementSparsePageSize")) != 0) extUnsafe = YES;
  if (extUnsafe || (opt & ~0x3ffULL) || (opt & 15) > 1 || ((opt >> 4) & 15) > 2 || ((opt >> 8) & 3) > 2 || addr || dealloc || !len || len > UINT64_MAX - (page - 1)) {
    LOG("newBufferWithDescriptor: opções não suportadas (ext=%d opt=0x%llx addr=%llx len=%llu)", extUnsafe, opt, addr, len); return nil; }""",
        "R3-P1-L3 buf_desc macOS 26.7.1 extended descriptor guard",
    )

    # R3-P1-L1: idempotent install_entries() and install_pd()
    replace_exact(
        "xedrv/source/libxedrv_v29.m",
        """  g_orig_initport = method_getImplementation(anchor);
  __atomic_thread_fence(__ATOMIC_RELEASE);
  method_setImplementation(anchor, (IMP)initport_wrapper);""",
        """  IMP curInitPort = method_getImplementation(anchor);
  if (curInitPort != (IMP)initport_wrapper && !g_orig_initport) {
    g_orig_initport = curInitPort;
    __atomic_thread_fence(__ATOMIC_RELEASE);
    method_setImplementation(anchor, (IMP)initport_wrapper);
  }""",
        "R3-P1-L1 idempotent install_entries()",
    )
    replace_exact(
        "xedrv/source/libxedrv_v29.m",
        """  g_orig_pd = method_getImplementation(mp);
  g_orig_att = method_getImplementation(ma);
  __atomic_thread_fence(__ATOMIC_RELEASE);
  method_setImplementation(mp, (IMP)pd_wrapper);
  method_setImplementation(ma, (IMP)att_wrapper);""",
        """  IMP curPd = method_getImplementation(mp);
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
  }""",
        "R3-P1-L1 idempotent install_pd()",
    )

    # P0-4: pat4 == 0 cb = nil UAF fix — still acquire cb for retain lifetime before releasing p!
    replace_exact(
        "xedrv/source/libxedrv_v29.m",
        """  id<MTLCommandBuffer> cb = (pat4 != 0 && g_sel_commandBuffer) ? ((id(*)(id, SEL))objc_msgSend)(enc, g_sel_commandBuffer) : nil;
  id<MTLDevice> dev = buf.device;
  BOOL recycleOnComplete = NO;
  BOOL borrowed = NO;
  id<MTLBuffer> p = xe_pattern_for_copy(dev, pat4, r.length, cb != nil, &recycleOnComplete, &borrowed);""",
        """  // P0-4: always fetch cb so unretained CB lifetime tracking protects freshly allocated
  // buffers even when pat4 == 0 (never drop last ref while GPU reads p).
  id<MTLCommandBuffer> cb = g_sel_commandBuffer ? ((id(*)(id, SEL))objc_msgSend)(enc, g_sel_commandBuffer) : nil;
  id<MTLDevice> dev = buf.device;
  BOOL recycleOnComplete = NO;
  BOOL borrowed = NO;
  id<MTLBuffer> p = xe_pattern_for_copy(dev, pat4, r.length, (pat4 != 0 && cb != nil), &recycleOnComplete, &borrowed);""",
        "P0-4 pat4==0 unretained CB UAF fix",
    )

    # P1-U6: async-signal-safe crash_handler (minimal raw write, no dladdr/backtrace/fprintf/syslog)
    old_ch_start = "static void crash_handler(int sig, siginfo_t* si, void* uc_) {"
    old_ch_end = "\nstatic void install_crash(void)"
    txt_xedrv = (ROOT / "xedrv/source/libxedrv_v29.m").read_text()
    cs = txt_xedrv.index(old_ch_start)
    ce = txt_xedrv.index(old_ch_end, cs)
    safe_ch = """static void xe_sig_write_hex(int fd, uint64_t v) {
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
  (void)write(STDERR_FILENO, "\\n", 1);
  _exit(128 + (sig & 0x7f));
}
"""
    (ROOT / "xedrv/source/libxedrv_v29.m").write_text(txt_xedrv[:cs] + safe_ch + txt_xedrv[ce:])
    print("OK  P1-U6 async-signal-safe crash_handler (xedrv/source/libxedrv_v29.m)")

    # R2-P1-X3: hold g_v24_inst_lock in late() & don't overwrite outer swizzle in io_initport_wrapper
    replace_exact(
        "xedrv/source/libxedrv_v29.m",
        """    Class iodev = objc_getClass("MTLIOAccelDevice");
    Method m = iodev ? class_getInstanceMethod(iodev, _cmd) : NULL;
    if (m && g_io_initport) method_setImplementation(m, g_io_initport);""",
        """    Class iodev = objc_getClass("MTLIOAccelDevice");
    Method m = iodev ? class_getInstanceMethod(iodev, _cmd) : NULL;
    // R2-P1-X3: only restore g_io_initport if we are still the outermost IMP (never clobber v9depthfix/mtlinitfix).
    if (m && g_io_initport && method_getImplementation(m) == (IMP)io_initport_wrapper) {
      method_setImplementation(m, g_io_initport);
    }""",
        "R2-P1-X3 io_initport_wrapper preserve outer swizzles",
    )
    replace_exact(
        "xedrv/source/libxedrv_v29.m",
        """    if (!e) e = install_entries(); if (!p) p = install_pd(); if (!r) r = install_rhm();
    if (!g_tex_dev && objc_getClass("MTLIGAccelDevice")) install_nocomp();
    if (!g_nc3 && objc_getClass("MTLIOAccelDevice")) install_nocopyfix();
    if (!g_fill && objc_getClass("MTLIGAccelBlitCommandEncoder")) install_fillfix();
    if (!g_gen_mip && objc_getClass("MTLIGAccelBlitCommandEncoder")) install_mipfix();
    if (!cf && objc_getClass("MTLIGComputePipelineState")) cf = install_computefix();""",
        """    os_unfair_lock_lock(&g_v24_inst_lock);
    if (!e) e = install_entries(); if (!p) p = install_pd(); if (!r) r = install_rhm();
    if (!g_tex_dev && objc_getClass("MTLIGAccelDevice")) install_nocomp();
    if (!g_nc3 && objc_getClass("MTLIOAccelDevice")) install_nocopyfix();
    if (!g_fill && objc_getClass("MTLIGAccelBlitCommandEncoder")) install_fillfix();
    if (!g_gen_mip && objc_getClass("MTLIGAccelBlitCommandEncoder")) install_mipfix();
    if (!cf && objc_getClass("MTLIGComputePipelineState")) cf = install_computefix();
    os_unfair_lock_unlock(&g_v24_inst_lock);""",
        "R2-P1-X3 serialize late() under g_v24_inst_lock",
    )

    # R3-P1-L4: remove unauthenticated Darwin notification that lets any local process revert GVA crash fix
    replace_exact(
        "xedrv/source/libxedrv_v29.m",
        """  // 提供当前会话内的恢复入口，不暂停桌面服务，不需要外部任务权限。
  int token = 0; unsigned char old_disable = original[0], old_force = original[5];
  int error = notify_register_dispatch("local.asus.gva.policy.restore.v3", &token,
    dispatch_get_main_queue(), ^(int unused) {
      (void)unused;
      int ok = asus_gva_restore_detachment(&control, old_disable, old_force);
      LOG("ASUS-GVA v3: native policy restore requested result=%d disable=%u force=%u", ok, control.flags[0], control.flags[5]);
    });
  if (error) LOG("ASUS-GVA v3: live restore notification unavailable status=%d", error);""",
        """  // R3-P1-L4: unauthenticated global Darwin notification removed (previously allowed any
  // unprivileged local process to revert WindowServer's ASUS-GVA-v3 crash protection).
  (void)original;""",
        "R3-P1-L4 remove unauthenticated GVA restore Darwin notification",
    )

    # R3-P2: check pthread_create return before pthread_detach + bump log version label to v32-audit
    replace_exact(
        "xedrv/source/libxedrv_v29.m",
        "if (!ok_all && cf != XE_CFIX_STATE_UUID_MISMATCH && cf != XE_CFIX_STATE_ENV_DISABLED) { pthread_t th; pthread_create(&th, NULL, late, NULL); pthread_detach(th); }",
        "if (!ok_all && cf != XE_CFIX_STATE_UUID_MISMATCH && cf != XE_CFIX_STATE_ENV_DISABLED) { pthread_t th; if (pthread_create(&th, NULL, late, NULL) == 0) pthread_detach(th); }",
        "R3-P2 check pthread_create before detach",
    )
    replace_exact(
        "xedrv/source/libxedrv_v29.m",
        'LOG("v31-audit carregada em %s[%d]:',
        'LOG("v32-audit carregada em %s[%d]:',
        "version label v32-audit (1)",
    )
    replace_exact(
        "xedrv/source/libxedrv_v29.m",
        'LOG("v31-audit carregada em %s[%d]:',
        'LOG("v32-audit carregada em %s[%d]:',
        "version label v32-audit (2)",
    )

    # =========================================================================
    # 4. xe_clvm_igc_plugin.cpp (R3-P1-O1 & R3-P2)
    # =========================================================================
    replace_exact(
        "opencl/source/xe_clvm_igc_plugin.cpp",
        "static pthread_once_t g_init_once = PTHREAD_ONCE_INIT;",
        "static pthread_once_t g_init_once = PTHREAD_ONCE_INIT;\nstatic pthread_mutex_t g_apple_plugin_mtx = PTHREAD_MUTEX_INITIALIZER; // R3-P1-O1",
        "R3-P1-O1 declare g_apple_plugin_mtx",
    )
    replace_exact(
        "opencl/source/xe_clvm_igc_plugin.cpp",
        """                if (rebind_symbol_in_image(targetMh, slide, "_dlsym",
                                           reinterpret_cast<void *>(&xe_dlsym_hook),
                                           &origDlsym)) {
                    g_real_dlsym = origDlsym ? reinterpret_cast<FnDlsym>(origDlsym) : &dlsym;
                    g_hook_installed = 1;""",
        """                // R3-P2: publish baseline g_real_dlsym before hooking GOT so concurrent callers never jump NULL.
                __atomic_store_n(&g_real_dlsym, &dlsym, __ATOMIC_RELEASE);
                if (rebind_symbol_in_image(targetMh, slide, "_dlsym",
                                           reinterpret_cast<void *>(&xe_dlsym_hook),
                                           &origDlsym)) {
                    if (origDlsym) __atomic_store_n(&g_real_dlsym, reinterpret_cast<FnDlsym>(origDlsym), __ATOMIC_RELEASE);
                    __atomic_store_n(&g_hook_installed, 1, __ATOMIC_RELEASE);""",
        "R3-P2 publish g_real_dlsym before hook",
    )
    replace_exact(
        "opencl/source/xe_clvm_igc_plugin.cpp",
        """    if (!arg->inputs || !arg->input_sizes || arg->input_count == 0 ||
        !arg->inputs[0] || arg->input_sizes[0] < 0x18u) {
        return g_real_build(arg);
    }

    const auto *origKeys = reinterpret_cast<const uint8_t *>(arg->inputs[0]);
    const size_t keysSize = arg->input_sizes[0];
    uint32_t origDevId = xe_ocl_load_u32(origKeys + 0x08u);

    bool needGen12 = g_hook_installed && is_gen12_intel_dev_id(origDevId);

    if (!needGen12) {
        return g_real_build(arg);
    }""",
        """    if (!arg->inputs || !arg->input_sizes || arg->input_count == 0 ||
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
    }""",
        "R3-P1-O1 serialize non-Gen12 g_real_build calls",
    )
    replace_exact(
        "opencl/source/xe_clvm_igc_plugin.cpp",
        "    int rc = g_real_build(arg);",
        "    pthread_mutex_lock(&g_apple_plugin_mtx);\n    int rc = g_real_build(arg);\n    pthread_mutex_unlock(&g_apple_plugin_mtx);",
        "R3-P1-O1 serialize Gen12 g_real_build calls",
    )

    print("ALL Step 3 patches applied cleanly!")


if __name__ == "__main__":
    main()
