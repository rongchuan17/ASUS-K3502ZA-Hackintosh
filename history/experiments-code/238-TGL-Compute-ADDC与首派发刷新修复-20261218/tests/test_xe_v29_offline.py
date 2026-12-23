#!/usr/bin/env python3
"""Run all Xe v29 offline regression + new compute-fix unit, adversarial,
real-binary IGA roundtrip, and fuzz tests in both -O2 and ASan+UBSan."""
from pathlib import Path
import ctypes
import subprocess as sp
import sys
import tempfile

WS = Path("/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122")
D238 = WS / "238-TGL-Compute-ADDC与首派发刷新修复-20261218"
X_SRC = D238 / "source"
D77 = WS / "77-Xe多切片纹理复用-20261216"
D92 = WS / "92-Xe零填充并发-20261216"
SCRATCH = Path("/Users/a123456/.gemini/antigravity/brain/18dec883-2d7b-4ef8-8f8d-7cd92609d89e/scratch")

MODES = [
    ("O2", ["-O2"]),
    ("ASAN_UBSAN", ["-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]),
]

# Reuse exact v28 extra test from 229-v26 to guarantee 0% regression
V28_TEST_PY = (WS / "229-v26全栈减负降耗两阶段构建与验收-20261217/tests/test_xe_v28.py").read_text()
_s = V28_TEST_PY.index('XE_V28_EXTRA_TEST = r"""') + len('XE_V28_EXTRA_TEST = r"""')
_e = V28_TEST_PY.index('"""', _s)
XE_V28_EXTRA_TEST = V28_TEST_PY[_s:_e]

XE_V29_COMPUTEFIX_TEST = r"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void put32(uint8_t *buf, size_t *off, uint32_t v) {
    memcpy(buf + *off, &v, 4);
    *off += 4;
}

static void emit16(uint8_t *buf, size_t *off, uint32_t w0, uint32_t w1, uint32_t w2, uint32_t w3) {
    put32(buf, off, w0); put32(buf, off, w1); put32(buf, off, w2); put32(buf, off, w3);
}

static void emit8(uint8_t *buf, size_t *off, uint32_t w0, uint32_t w1) {
    put32(buf, off, w0); put32(buf, off, w1);
}

static void test_addc_positive_cases(void) {
    // 1. Exact bin_plain_simd8 pattern: mach r3.0 -> shl -> addc r5.2, r3.0, r43.7 -> mov r6.0, acc0.0 -> uncmpt mov r44.5, r5.2
    {
        uint8_t code[128] = {0};
        size_t off = 0;
        emit16(code, &off, 0x80000049u, 0x03050262u, 0x02002be4u, 0x000047a4u); // mach r3.0
        emit8 (code, &off, 0x622c0069u, 0x00316262u);                           // shl
        size_t addc_off = off;
        emit16(code, &off, 0x8000024eu, 0x05450222u, 0x02000304u, 0x00002be4u); // addc r5.2, r3.0, r43.7
        emit8 (code, &off, 0xe2060061u, 0x00012004u);                           // mov r6.0, acc0.0
        size_t mov_off = off;
        emit16(code, &off, 0x80000261u, 0x2ca50aa0u, 0x00000544u, 0x00000000u); // mov r44.5, r5.2
        emit16(code, &off, 0x80000240u, 0x2c450220u, 0x02000604u, 0x00002c44u); // add r44.2, r6.0, r44.2
        int skipped = 0;
        int n = xe_patch_gen12_addc_subreg(code, (uint32_t)off, "plain_simd8", 8, &skipped);
        assert(n == 1 && skipped == 0);
        assert(xe_load_u32(code + addc_off + 4) == 0x03050222u); // r3.0
        assert(xe_load_u32(code + mov_off + 8) == 0x00000304u);  // src0=r3.0
        // Idempotent second pass must be no-op
        assert(xe_patch_gen12_addc_subreg(code, (uint32_t)off, "plain_simd8", 8, &skipped) == 0);
    }

    // 2. Exact bin_unif_bias_simd16 pattern: mach r5.0 -> addc r41.1 -> cmpt mov r40.1, r41.1 (0xc8) -> mov r5.0, acc0.0 -> mov r41.1, 0.0
    {
        uint8_t code[128] = {0};
        size_t off = 0;
        emit16(code, &off, 0x80000049u, 0x05050262u, 0x02002944u, 0x000026a4u); // mach r5.0
        size_t addc_off = off;
        emit16(code, &off, 0x8000014eu, 0x29250222u, 0x02000504u, 0x00002944u); // addc r41.1, r5.0, r41.2
        size_t mov_off = off;
        emit8 (code, &off, 0x62280161u, 0x000129c8u);                           // cmpt mov r40.1, r41.1
        emit8 (code, &off, 0xe2050061u, 0x00012004u);                           // mov r5.0, acc0.0
        emit8 (code, &off, 0xa2290061u, 0x00010060u);                           // mov r41.1, 0.0
        int skipped = 0;
        int n = xe_patch_gen12_addc_subreg(code, (uint32_t)off, "unif_bias_simd16", 16, &skipped);
        assert(n == 1 && skipped == 0);
        assert(xe_load_u32(code + addc_off + 4) == 0x05050222u); // r5.0
        assert(xe_load_u32(code + mov_off + 4) == 0x00010560u);  // cmpt mov r40.1, r5.0 (0x60!)
    }

    // 3. Exhaustive check of ALL 9 Gen12 compacted mov (M,N) -> (M,0) encodings + subb (0x4f)
    static const struct { uint32_t sub; uint8_t inLo; uint8_t outLo; } kCmptCases[9] = {
        {1, 0x20, 0x00}, {1, 0xc8, 0x60},
        {2, 0x40, 0x00},
        {3, 0x78, 0x00}, {3, 0xe0, 0x98},
        {4, 0x58, 0x00}, {5, 0x70, 0x00}, {6, 0x68, 0x00}, {7, 0x80, 0x00},
    };
    for (int i = 0; i < 9; ++i) {
        uint8_t code[128] = {0};
        size_t off = 0;
        uint32_t op = (i & 1) ? 0x4fu : 0x4eu; // test both addc and subb
        emit16(code, &off, 0x80000049u, 0x07050262u, 0x02002944u, 0x000026a4u); // mach r7.0
        size_t addc_off = off;
        emit16(code, &off, 0x80000100u | op, 0x29050222u | (kCmptCases[i].sub << 21), 0x02000704u, 0x00002a04u);
        size_t mov_off = off;
        emit8 (code, &off, 0x62280161u, 0x00012900u | kCmptCases[i].inLo);
        emit8 (code, &off, 0xe2070061u, 0x00012004u); // mov r7.0, acc0.0
        int skipped = 0;
        int n = xe_patch_gen12_addc_subreg(code, (uint32_t)off, "cmpt_all9", 16, &skipped);
        assert(n == 1 && skipped == 0);
        assert(xe_load_u32(code + addc_off + 4) == 0x07050222u);
        assert(xe_load_u32(code + mov_off + 4) == (0x00010700u | kCmptCases[i].outLo));
    }
}

static void test_addc_negative_safety_cases(void) {
    // Neg 1: Persistent live src0Reg (NO mach before, NO overwrite of src0Reg after -> pointer addc!) MUST SKIP!
    {
        uint8_t code[128] = {0}, orig[128] = {0};
        size_t off = 0;
        emit16(code, &off, 0x8000014eu, 0x29250222u, 0x02000404u, 0x00002a04u); // addc r41.1, r4.0, r42.0
        emit8 (code, &off, 0x62280161u, 0x000129c8u);                           // mov r40.1, r41.1
        emit8 (code, &off, 0xe2090061u, 0x00012004u);                           // mov r9.0, acc0.0 (NOT r4!)
        memcpy(orig, code, off);
        int skipped = 0;
        assert(xe_patch_gen12_addc_subreg(code, (uint32_t)off, "neg_live_src0", 16, &skipped) == 0);
        assert(skipped == 1 && memcmp(code, orig, off) == 0);
    }

    // Neg 2: src0Reg clobbered by mov r5.0, acc0.0 BEFORE mov r40.1, r41.1 -> MUST SKIP!
    {
        uint8_t code[128] = {0}, orig[128] = {0};
        size_t off = 0;
        emit16(code, &off, 0x80000049u, 0x05050262u, 0x02002944u, 0x000026a4u); // mach r5.0
        emit16(code, &off, 0x8000014eu, 0x29250222u, 0x02000504u, 0x00002944u); // addc r41.1, r5.0, r41.2
        emit8 (code, &off, 0xe2050061u, 0x00012004u);                           // mov r5.0, acc0.0 BEFORE mov!
        emit8 (code, &off, 0x62280161u, 0x000129c8u);                           // mov r40.1, r41.1
        memcpy(orig, code, off);
        int skipped = 0;
        assert(xe_patch_gen12_addc_subreg(code, (uint32_t)off, "neg_clobber", 16, &skipped) == 0);
        assert(skipped == 1 && memcmp(code, orig, off) == 0);
    }

    // Neg 3: r41.1 read a SECOND time after mov -> MUST SKIP!
    {
        uint8_t code[128] = {0}, orig[128] = {0};
        size_t off = 0;
        emit16(code, &off, 0x80000049u, 0x05050262u, 0x02002944u, 0x000026a4u); // mach r5.0
        emit16(code, &off, 0x8000014eu, 0x29250222u, 0x02000504u, 0x00002944u); // addc r41.1, r5.0, r41.2
        emit8 (code, &off, 0x62280161u, 0x000129c8u);                           // mov r40.1, r41.1
        emit8 (code, &off, 0xe2050061u, 0x00012004u);                           // mov r5.0, acc0.0
        emit16(code, &off, 0x80000140u, 0x2c050220u, 0x02002924u, 0x00000604u); // add r44.0, r41.1, r6.0 (2nd read!)
        memcpy(orig, code, off);
        int skipped = 0;
        assert(xe_patch_gen12_addc_subreg(code, (uint32_t)off, "neg_multiuse", 16, &skipped) == 0);
        assert(skipped == 1 && memcmp(code, orig, off) == 0);
    }

    // Neg 4: Predicated addc -> MUST SKIP!
    {
        uint8_t code[128] = {0}, orig[128] = {0};
        size_t off = 0;
        emit16(code, &off, 0x80000049u, 0x05050262u, 0x02002944u, 0x000026a4u);
        emit16(code, &off, 0x8001014eu, 0x29250222u, 0x02000504u, 0x00002944u); // predicated (f0.0)
        emit8 (code, &off, 0x62280161u, 0x000129c8u);
        emit8 (code, &off, 0xe2050061u, 0x00012004u);
        memcpy(orig, code, off);
        int skipped = 0;
        assert(xe_patch_gen12_addc_subreg(code, (uint32_t)off, "neg_pred", 16, &skipped) == 0);
        assert(skipped == 0 && memcmp(code, orig, off) == 0);
    }

    // Neg 5: src1 aliases dst (r41.1 = addc(r5.0, r41.1)) -> MUST SKIP!
    {
        uint8_t code[128] = {0}, orig[128] = {0};
        size_t off = 0;
        emit16(code, &off, 0x80000049u, 0x05050262u, 0x02002924u, 0x000026a4u);
        emit16(code, &off, 0x8000014eu, 0x29250222u, 0x02000504u, 0x00002924u); // src1=r41.1 == dst!
        emit8 (code, &off, 0x62280161u, 0x000129c8u);
        emit8 (code, &off, 0xe2050061u, 0x00012004u);
        memcpy(orig, code, off);
        int skipped = 0;
        assert(xe_patch_gen12_addc_subreg(code, (uint32_t)off, "neg_alias", 16, &skipped) == 0);
        assert(skipped == 0 && memcmp(code, orig, off) == 0);
    }

    // Neg 6: Fuzz 4000 random & truncated buffers (tests ASan + UBSan cleanliness)
    uint32_t rng = 0xdeadbeefu;
    uint8_t fuzz[256];
    for (int t = 0; t < 4000; ++t) {
        uint32_t len = (uint32_t)(t % 256);
        for (uint32_t i = 0; i < len; ++i) {
            rng = rng * 1664525u + 1013904223u;
            fuzz[i] = (uint8_t)(rng >> 24);
        }
        int sk = 0;
        (void)xe_patch_gen12_addc_subreg(fuzz, len, NULL, 8, &sk);
    }
}

static void test_pipe_control_cases(void) {
    // 1. Serial disp #0: 0x001010a0 + 0x00000480 + GPGPU_WALKER (len=15 dwords) -> upgrade 2 + append 1!
    {
        uint32_t buf[64] = {0};
        uint8_t *b = (uint8_t *)buf;
        buf[0] = 0x7a000004u; buf[1] = 0x001010a0u; // PC #1
        buf[6] = 0x7a000004u; buf[7] = 0x00000480u; // PC #2
        buf[12] = 0x7105000du;                      // GPGPU_WALKER (15 dwords -> buf[12..26])
        int upg = 0, app = 0;
        uint8_t *end0 = b + 27 * 4;
        uint8_t *lim  = b + 64 * 4;
        uint8_t *end1 = xe_fix_compute_pipe_controls_buf(b, end0, lim, 0, 0x40000000ull, &upg, &app);
        assert(upg == 2 && app == 1 && end1 == end0 + 24);
        assert(buf[1] == 0x001012a0u);
        assert(buf[7] == 0x001006acu);
        assert(buf[27] == 0x7a000004u && buf[28] == 0x001046a0u);
        assert(buf[29] == 0x40000010u && buf[30] == 0u && buf[31] == 0u && buf[32] == 0u);
    }

    // 2. Serial disp #1: GPGPU_WALKER + trailing 0x001044a0 -> upgrade 1, NO double-append!
    {
        uint32_t buf[64] = {0};
        uint8_t *b = (uint8_t *)buf;
        buf[0] = 0x7105000du;
        buf[15] = 0x7a000004u; buf[16] = 0x001044a0u; buf[17] = 0x40000010u;
        int upg = 0, app = 0;
        uint8_t *end0 = b + 21 * 4;
        uint8_t *end1 = xe_fix_compute_pipe_controls_buf(b, end0, b + 64 * 4, 0, 0x40000000ull, &upg, &app);
        assert(upg == 1 && app == 0 && end1 == end0);
        assert(buf[16] == 0x001046a0u);
    }

    // 3. Concurrent encoder: GPGPU_WALKER without trailing PC -> MUST NOT append!
    {
        uint32_t buf[64] = {0};
        uint8_t *b = (uint8_t *)buf;
        buf[0] = 0x7105000du;
        int upg = 0, app = 0;
        uint8_t *end0 = b + 15 * 4;
        uint8_t *end1 = xe_fix_compute_pipe_controls_buf(b, end0, b + 64 * 4, 1, 0x40000000ull, &upg, &app);
        assert(upg == 0 && app == 0 && end1 == end0);
    }

    // 4. Tight limit (end + 20 == limit) or invalid scratchAddr -> MUST NOT append past limit!
    {
        uint32_t buf[32] = {0};
        uint8_t *b = (uint8_t *)buf;
        buf[0] = 0x7105000du;
        int upg = 0, app = 0;
        uint8_t *end0 = b + 15 * 4;
        assert(xe_fix_compute_pipe_controls_buf(b, end0, end0 + 20, 0, 0x40000000ull, &upg, &app) == end0 && app == 0);
        assert(xe_fix_compute_pipe_controls_buf(b, end0, end0 + 24, 0, 0ull, &upg, &app) == end0 && app == 0);
        assert(xe_fix_compute_pipe_controls_buf(b, end0, end0 + 24, 0, 0x40000001ull, &upg, &app) == end0 && app == 0);
    }

    // 5. Payload with non-zero imm (dw4!=0) matching 0x7a000004/0x00000480 -> MUST NOT falsely upgrade!
    {
        uint32_t buf[16] = {0};
        uint8_t *b = (uint8_t *)buf;
        buf[0] = 0x7a000004u; buf[1] = 0x00000480u; buf[4] = 0x12345678u;
        int upg = 0, app = 0;
        xe_fix_compute_pipe_controls_buf(b, b + 24, b + 64, 0, 0x40000000ull, &upg, &app);
        assert(upg == 0 && buf[1] == 0x00000480u);
    }

    // 6. Mach-O LC_UUID verification
    {
        struct {
            struct mach_header_64 mh;
            struct uuid_command uc;
        } fake = {0};
        fake.mh.magic = MH_MAGIC_64;
        fake.mh.ncmds = 1;
        fake.uc.cmd = LC_UUID;
        fake.uc.cmdsize = sizeof(struct uuid_command);
        memcpy(fake.uc.uuid, kXeTglDriverUuid, 16);
        assert(xe_cfix_verify_macho_uuid(&fake) == 1);
        fake.uc.uuid[15] ^= 1u;
        assert(xe_cfix_verify_macho_uuid(&fake) == 0);
        fake.uc.uuid[15] ^= 1u;
        fake.mh.magic = 0x12345678u;
        assert(xe_cfix_verify_macho_uuid(&fake) == 0);
    }
}

int main(int argc, char **argv) {
    test_addc_positive_cases();
    test_addc_negative_safety_cases();
    test_pipe_control_cases();

    // Optional real binary patch-to-file mode for Python IGA roundtrip verification
    if (argc == 4 && strcmp(argv[1], "--patch-bin") == 0) {
        FILE *fi = fopen(argv[2], "rb");
        assert(fi != NULL);
        fseek(fi, 0, SEEK_END);
        long sz = ftell(fi);
        fseek(fi, 0, SEEK_SET);
        uint8_t *buf = (uint8_t *)malloc((size_t)sz);
        assert(buf && fread(buf, 1, (size_t)sz, fi) == (size_t)sz);
        fclose(fi);
        int skipped = 0;
        int patched = xe_patch_gen12_addc_subreg(buf, (uint32_t)sz, argv[2], 0, &skipped);
        FILE *fo = fopen(argv[3], "wb");
        assert(fo && fwrite(buf, 1, (size_t)sz, fo) == (size_t)sz);
        fclose(fo);
        free(buf);
        printf("PATCH_BIN patched=%d skipped=%d size=%ld\n", patched, skipped, sz);
        return 0;
    }

    printf("PASS xe_v29_computefix pos=11 neg=6 fuzz=4000 pc=6 uuid=3\n");
    return 0;
}
"""


def run_cmd(argv, timeout=60):
    p = sp.run(argv, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        print("FAIL:", " ".join(map(str, argv)), file=sys.stderr)
        print(p.stdout, file=sys.stderr)
        print(p.stderr, file=sys.stderr)
        sys.exit(1)
    return p.stdout.strip()


def verify_iga_roundtrip(patch_bin_exe: Path, td: Path) -> str:
    lib = ctypes.CDLL("/Library/GPUBundles/AppleIntelGraphicsShared.bundle/Contents/MacOS/libigc.dylib")
    class CtxOpts(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_size_t), ("gen", ctypes.c_uint32), ("pad", ctypes.c_uint32)]
    class DisOpts(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_size_t), ("fmt_opts", ctypes.c_uint32), ("dec_opts", ctypes.c_uint32)]
    ctx = ctypes.c_void_p()
    assert lib.iga_context_create(ctypes.byref(CtxOpts(16, 0xc0001, 0)), ctypes.byref(ctx)) == 0
    dopts = DisOpts(16, 0x2c, 0)
    lib.iga_context_disassemble.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_char_p)
    ]

    cases = [
        ("bin_plain_simd16.code",     0, 0, None),
        ("bin_plain_simd8.code",      1, 0, "addc (1|M0)              r3.0<1>:ud"),
        ("bin_unif_bias_simd16.code", 1, 0, "addc (1|M0)              r5.0<1>:ud"),
        ("bin_chan_bias_simd16.code", 1, 0, "addc (1|M0)              r6.0<1>:ud"),
        ("bin_chan_bias_simd8.code",  1, 0, "addc (1|M0)              r3.0<1>:ud"),
    ]
    checked = 0
    for nm, exp_p, exp_s, exp_asm in cases:
        src_p = SCRATCH / nm
        if not src_p.exists():
            continue
        dst_p = td / f"patched_{nm}"
        out = run_cmd([str(patch_bin_exe), "--patch-bin", str(src_p), str(dst_p)])
        assert f"patched={exp_p} skipped={exp_s}" in out, f"{nm}: {out}"
        raw = dst_p.read_bytes()
        if exp_p == 0:
            assert raw == src_p.read_bytes(), f"{nm} should be untouched"
        dis_ptr = ctypes.c_char_p()
        st = lib.iga_context_disassemble(ctx, ctypes.byref(dopts), raw, len(raw), None, None, ctypes.byref(dis_ptr))
        assert st == 0 and dis_ptr.value, f"IGA disassemble failed for {nm}: st={st}"
        asm = dis_ptr.value.decode("utf-8", "replace")
        # Ensure zero non-.0 addc (1|M0) remain in any patched binary
        for line in asm.splitlines():
            if "addc (1|M0)" in line:
                assert ".0<1>:ud" in line, f"Remaining non-.0 addc in {nm}: {line}"
        if exp_asm:
            assert exp_asm in asm, f"Missing expected '{exp_asm}' in {nm}"
        checked += 1
    assert checked == 5, f"Expected 5 real GEN12 binaries, checked {checked}"
    return f"IGA_ROUNDTRIP_PASS binaries={checked} zero_nonzero_addc_remaining=1"


def main():
    logs = []
    xe_src = (X_SRC / "libxedrv_v29.m").read_text()
    xe_no_ctor = xe_src.replace("__attribute__((constructor)) static void xedrv17_init", "static void xedrv17_init")

    with tempfile.TemporaryDirectory() as td_str:
        td = Path(td_str)

        # 1. xe/mock77
        d = td / "xe_mock77"; d.mkdir()
        m77 = d / "mock1.m"
        m77.write_text(xe_no_ctor + "\n" + (D77 / "工具/mock.m").read_text())
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-DFIX=1", "-I", str(X_SRC), "-fblocks", "-fno-objc-arc",
                     "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface",
                     "-framework", "CoreFoundation", str(m77), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] xe/mock77 ({label}): {res.splitlines()[-1] if res else 'ok'}"
            print(line); logs.append(line)

        # 2. xe/fail77
        d = td / "xe_fail77"; d.mkdir()
        s_idx = xe_src.index("static id<MTLTexture> xe_new_mip_scratch(")
        e_idx = xe_src.index("static void install_mipfix(void)")
        (d / "b.h").write_text(xe_src[s_idx:e_idx].replace("static void w_gen_mip(", "static void mip_b("))
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-fblocks", "-fno-objc-arc", "-I", str(d),
                     str(D77 / "工具/fail.m"), "-framework", "Foundation", "-framework", "Metal", "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] xe/fail77 ({label}): {res.splitlines()[-1] if res else 'ok'}"
            print(line); logs.append(line)

        # 3. xe/zero92
        d = td / "xe_zero92"; d.mkdir()
        s_idx = xe_src.index("#define XE_PAT_LEN 65536")
        e_idx = xe_src.index("static BOOL xe_fill_as_copy(")
        (d / "zero.inc").write_text(xe_src[s_idx:e_idx])
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-fblocks", "-fno-objc-arc", "-Werror",
                     "-framework", "Foundation", "-framework", "Metal",
                     "-I", str(d), '-DINPUT="zero.inc"', "-DNEW=1",
                     str(D92 / "工具/mock.m"), "-o", str(out)])
            reps = "50000" if label == "O2" else "1000"
            res = run_cmd([str(out), reps])
            line = f"[PASS] xe/zero92 ({label}): {' | '.join(res.splitlines())}"
            print(line); logs.append(line)

        # 4. xe/v28_extra
        d = td / "xe_v28_extra"; d.mkdir()
        ex = d / "extra.m"
        ex.write_text(xe_no_ctor + "\n" + XE_V28_EXTRA_TEST)
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-I", str(X_SRC), "-fblocks", "-fno-objc-arc",
                     "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface",
                     "-framework", "CoreFoundation", str(ex), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] xe/v28_extra ({label}): {res.splitlines()[-1] if res else 'ok'}"
            print(line); logs.append(line)

        # 5. xe/v29_computefix (NEW: ADDC + PIPE_CONTROL + UUID + fuzz + IGA roundtrip)
        d = td / "xe_v29_cfix"; d.mkdir()
        cf = d / "cfix.m"
        cf.write_text(xe_no_ctor + "\n" + XE_V29_COMPUTEFIX_TEST)
        o2_bin = None
        for label, flags in MODES:
            out = d / f"bin_{label}"
            run_cmd(["clang", *flags, "-Wall", "-Wextra", "-Wno-unused-parameter",
                     "-Wno-deprecated-declarations", "-Wno-unused-function",
                     "-I", str(X_SRC), "-fblocks", "-fno-objc-arc",
                     "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface",
                     "-framework", "CoreFoundation", str(cf), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] xe/v29_computefix ({label}): {res.splitlines()[-1] if res else 'ok'}"
            print(line); logs.append(line)
            if label == "O2":
                o2_bin = out

        # 6. Real GEN12 binary IGA disassemble verification
        iga_res = verify_iga_roundtrip(o2_bin, d)
        line = f"[PASS] xe/v29_iga_roundtrip: {iga_res}"
        print(line); logs.append(line)

    (D238 / "tests/xe_v29_offline.log").write_text("\n".join(logs) + "\n")
    print(f"ALL {len(logs)} XE v29 OFFLINE TEST RUNS PASSED.")


if __name__ == "__main__":
    main()
