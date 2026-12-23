"""Dual-mode (-O2 + ASan/UBSan) tests for CCS6 ASUSPostResetL3MocsRestore + extracted kern_gen11 xeRecExFix."""
from pathlib import Path
import hashlib, re, struct, subprocess, sys

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "source"
TMP = ROOT / "tmp"
TMP.mkdir(exist_ok=True)

TGL = Path("/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics")
assert TGL.is_file(), f"Missing {TGL}"
tgl_bytes = TGL.read_bytes()
tgl_sha = hashlib.sha256(tgl_bytes).hexdigest()

# 1. Resolve exact symbol file offsets in AppleIntelTGLGraphics via nm + otool -l
nm_out = subprocess.check_output(["nm", "-n", str(TGL)], text=True)
syms = {}
for line in nm_out.splitlines():
    parts = line.split()
    if len(parts) >= 3 and re.match(r"^[0-9a-f]{16}$", parts[0]):
        syms.setdefault(parts[2], []).append(int(parts[0], 16))

lncf_va = syms["__ZL28g_cInitGfxL3ControlRegisters"][0]
# Select the 64-entry table used by IntelTGLMemoryManager::initMOCSTableEntries (0xbecd8)
gmocs_vas = syms["__ZL41g_cInitGfxMemoryInterfaceControlRegisters"]
assert 0xbecd8 in gmocs_vas, f"Expected 0xbecd8 in {list(map(hex, gmocs_vas))}"
gmocs_va = 0xbecd8

# Map __TEXT vmaddr -> fileoff
ot = subprocess.check_output(["otool", "-l", str(TGL)], text=True).splitlines()
text_vm = text_fo = None
for i, l in enumerate(ot):
    if "segname __TEXT" in l:
        text_vm = int(ot[i + 1].split()[1], 16)
        text_fo = int(ot[i + 3].split()[1])
        break
assert text_vm is not None

lncf_vals = struct.unpack_from("<32I", tgl_bytes, text_fo + (lncf_va - text_vm))
gmocs_vals = struct.unpack_from("<64I", tgl_bytes, text_fo + (gmocs_va - text_vm))
assert lncf_vals[16] == 0x00300030, f"Unexpected LNCFCMOCS[16]: {hex(lncf_vals[16])}"

# 2. Static audit: every register in ASUSPostResetL3MocsRestore must be in FORCEWAKE_RENDER or FORCEWAKE_GT
#    and absent from Apple's populateResetRegisterList() (except optional diff-only GLOBAL_MOCS 0x4090).
hpp_fw = (SRC / "kern_gen11.hpp").read_text()
fw_ranges = [
    (int(a, 16), int(b, 16), dom)
    for a, b, dom in re.findall(r"GEN_FW_RANGE\((0x[0-9a-fA-F]+),\s*(0x[0-9a-fA-F]+),\s*(FORCEWAKE_\w+)\)", hpp_fw)
]
assert fw_ranges, "Failed to parse __gen11_fw_ranges"


def fw_domain(off):
    for lo, hi, dom in fw_ranges:
        if lo <= off <= hi:
            return dom
    return None


l3_hpp = (SRC / "ASUSPostResetL3MocsRestore.hpp").read_text()
aux_entries = [
    (int(r, 16), m == "true")
    for r, m in re.findall(r"\{(0x[0-9A-Fa-f]+)u,\s*(true|false)\}", l3_hpp)
]
assert len(aux_entries) == 23, f"Expected 23 aux regs, got {len(aux_entries)}"
for i in range(32):
    assert fw_domain(0xB020 + i * 4) == "FORCEWAKE_RENDER"
for i in range(64):
    assert fw_domain(0x4000 + i * 4) == "FORCEWAKE_GT"
for off, _ in aux_entries:
    assert fw_domain(off) == "FORCEWAKE_RENDER", f"Aux reg {hex(off)} not in FORCEWAKE_RENDER: {fw_domain(off)}"

# Static check: pub32 + pub64 count in xeFwIdleWorker <= arrsize(lastDiagVals) (320)
ksrc = (SRC / "kern_gen11.cpp").read_text()
m_arr = re.search(r"static uint64_t lastDiagVals\[(\d+)\]", ksrc)
assert m_arr
diag_cap = int(m_arr.group(1))
idle_start = ksrc.index("static void xeFwIdleWorker(")
idle_end = ksrc.index("if (allPublished) diagPublishedOnce = true;", idle_start)
pub_count = len(re.findall(r"\bpub(?:32|64)\(", ksrc[idle_start:idle_end]))
assert pub_count == 304 and pub_count <= diag_cap, f"pub_count={pub_count} cap={diag_cap}"

# 3. Generate apple_mocs_tables.inc and extracted_exfix.inc
(TMP / "apple_mocs_tables.inc").write_text(
    "static const uint32_t kAppleLncfMocs[32] = {\n    "
    + ", ".join(f"0x{v:08x}u" for v in lncf_vals)
    + "\n};\n"
    "static const uint32_t kAppleGlobalMocs[64] = {\n    "
    + ", ".join(f"0x{v:08x}u" for v in gmocs_vals)
    + "\n};\n"
)

ex_a = ksrc.index("static const uint32_t kXeRecEx[5] =")
ex_b = ksrc.index('#include "ASUSSharedResetOrder.hpp"', ex_a)
ex_slice = ksrc[ex_a:ex_b]
# Remove unrelated globals that live right after gRecExGoodOk (gOrgS5Proc, gRecPendAcc, gRecPendMmio)
ex_slice = re.sub(r"static mach_vm_address_t gOrgS5Proc = 0;\n", "", ex_slice)
ex_slice = re.sub(r"static void \*volatile gRecPendAcc = nullptr;\n", "", ex_slice)
ex_slice = re.sub(r"static volatile uint8_t \*volatile gRecPendMmio = nullptr;\n", "", ex_slice)
(TMP / "extracted_exfix.inc").write_text(ex_slice)

print(f"AppleIntelTGLGraphics sha256={tgl_sha}")
print(f"STATIC_AUDIT PASS: 32 LNCF + 23 Aux in FORCEWAKE_RENDER, 64 GLOBAL_MOCS in FORCEWAKE_GT, pub_slots={pub_count}/{diag_cap}")

# 4. Compile & execute in dual mode (-O2 and ASan+UBSan) with -Wall -Wextra -Werror
modes = [
    ("O2", ["-O2"]),
    ("ASAN_UBSAN", ["-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-fno-omit-frame-pointer"]),
]
for label, extra in modes:
    out_bin = TMP / f"l3mocs-{label}"
    cmd = [
        "clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
        f"-I{SRC}", f"-I{TMP}", *extra,
        str(ROOT / "tests/l3mocs.cpp"), "-o", str(out_bin),
    ]
    subprocess.run(cmd, check=True)
    res = subprocess.run([str(out_bin)], capture_output=True, text=True, check=True)
    print(f"=== MODE {label} ===")
    print(res.stdout.strip())
    assert "ALL_L3MOCS_TESTS_PASS" in res.stdout

print("PASS l3mocs dual-mode suite")
