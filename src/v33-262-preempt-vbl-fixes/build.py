"""Isolated 262 preemption-template + 0x2580-overwrite fix candidate (NootedGreenK3502ZAV32PreemptWaFix2.kext) with strict nm -u symbol gate."""
from pathlib import Path
import json, plistlib, re, subprocess, hashlib, os, argparse

parser = argparse.ArgumentParser()
parser.add_argument("--out-dir", default="candidate-build")
parser.add_argument("--kext-name", default="NootedGreenK3502ZAV32PreemptWaFix2.kext")
args = parser.parse_args()

ROOT = Path(__file__).resolve().parent
mode = "candidate"
SRC = ROOT / "source"
WORKSPACE = ROOT.parent.parent
DEPS = WORKSPACE / "04-原始工程快照/02-ChatGPT服务器工程/work/asus-upgrade-latest/build/deps"
SDK = DEPS / "MacKernelSDK"
LILU = DEPS / "Lilu.kext/Contents/Resources"
V30_BIN = WORKSPACE / "250-v30三次审计问题分析与修复-20261220/kernel/candidate-build-final/NootedGreenK3502ZAV30AuditFix.kext/Contents/MacOS/NootedGreen"
assert SDK.is_dir() and LILU.is_dir(), f"Missing pinned deps under {DEPS}"
assert V30_BIN.is_file(), f"Missing V30 reference binary: {V30_BIN}"

BUILD = ROOT / args.out_dir
if BUILD.exists():
    raise FileExistsError("Preserve existing builds in a separate directory first")
BUILD.mkdir()
TMP = BUILD / "objects"
TMP.mkdir()
OUT = BUILD / args.kext_name
C = OUT / "Contents"
(C / "MacOS").mkdir(parents=True)


def source_manifest():
    return {
        str(p.relative_to(SRC)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(SRC.rglob("*"))
        if p.is_file()
    }


source_before = source_manifest()
(BUILD / "source-manifest-before.json").write_text(json.dumps(source_before, sort_keys=True, indent=2) + "\n")


def verify_source_manifest(stage):
    observed = source_manifest()
    (BUILD / ("source-manifest-" + stage + ".json")).write_text(json.dumps(observed, sort_keys=True, indent=2) + "\n")
    if observed != source_before:
        drift = {
            "stage": stage,
            "added": sorted(set(observed) - set(source_before)),
            "removed": sorted(set(source_before) - set(observed)),
            "changed": sorted(k for k in source_before if k in observed and source_before[k] != observed[k]),
        }
        (BUILD / "source-drift.json").write_text(json.dumps(drift, sort_keys=True, indent=2) + "\n")
        raise RuntimeError("Source changed during build; output is not qualified: " + json.dumps(drift))


text = (SRC / "Info.plist").read_text()
for key, value in {
    "PRODUCT_BUNDLE_IDENTIFIER": "com.StezzaPilot.NootedGreen",
    "PRODUCT_NAME:rfc1034identifier": "NootedGreen",
    "PRODUCT_NAME": "NootedGreen",
    "EXECUTABLE_NAME": "NootedGreen",
    "MODULE_VERSION": "1.32.4",
    "CURRENT_PROJECT_VERSION": "1.32.4",
    "DEVELOPMENT_LANGUAGE": "en",
    "MODULE_NAME": "com.StezzaPilot.NootedGreen",
}.items():
    text = text.replace("$(" + key + ")", value)
(C / "Info.plist").write_text(text)
plistlib.loads(text.encode())

(TMP / "info.c").write_text(
    '#include <mach/mach_types.h>\n'
    'extern kern_return_t NootedGreen_kern_start(kmod_info_t *,void *);\n'
    'extern kern_return_t NootedGreen_kern_stop(kmod_info_t *,void *);\n'
    '__attribute__((visibility("default"))) KMOD_EXPLICIT_DECL(com.StezzaPilot.NootedGreen,"1.32.4",NootedGreen_kern_start,NootedGreen_kern_stop)\n'
    '__private_extern__ kmod_start_func_t *_realmain=0;\n'
    '__private_extern__ kmod_stop_func_t *_antimain=0;\n'
    '__private_extern__ int _kext_apple_cc=__APPLE_CC__;\n'
)

flags = [
    "-arch", "x86_64", "-mkernel", "-nostdinc", "-fno-builtin", "-fno-common",
    "-fno-stack-protector", "-mmacosx-version-min=13.0", "-mmmx", "-msse", "-msse2",
    "-DKERNEL", "-DKERNEL_PRIVATE", "-DDRIVER_PRIVATE", "-DAPPLE", "-DNeXT",
    "-DPRODUCT_NAME=NootedGreen",
    "-DMODULE_VERSION=1.32.4", "-isystem", str(SDK / "Headers"), "-I" + str(LILU),
    "-O2", "-g",
]

log = []


def run(argv):
    p = subprocess.run(argv, capture_output=True, text=True, env={**os.environ, "SOURCE_DATE_EPOCH": "1793638800"})
    log.append({"argv": argv, "returncode": p.returncode, "stdout": p.stdout, "stderr": p.stderr})
    (BUILD / "log.json").write_text(json.dumps(log, indent=2) + "\n")
    assert p.returncode == 0, p.stderr
    return p.stdout


run(["/usr/bin/clang", *flags, "-c", str(TMP / "info.c"), "-o", str(TMP / "info.o")])
names = (
    "DisplayMergeNub DYLDPatches Firmware FirmwareADLP HDMI IntelDPLinkTraining "
    "kern_gen11 kern_genx kern_green kern_patcherplus kern_start kern_xepm"
).split()
for source in [*(SRC / (name + ".cpp") for name in names), LILU / "Library/plugin_start.cpp"]:
    run([
        "/usr/bin/clang++", *flags, "-std=gnu++17", "-nostdinc++", "-fno-exceptions",
        "-fno-rtti", "-fapple-kext", "-Wno-deprecated-declarations",
        "-Wno-inconsistent-missing-override", "-Wno-unused-parameter",
        "-c", str(source), "-o", str(TMP / (source.stem + ".o")),
    ])

verify_source_manifest("compiled")
binary = C / "MacOS/NootedGreen"
run([
    "/usr/bin/clang++", "-arch", "x86_64", "-mkernel", "-nostdlib", "-static",
    "-Xlinker", "-kext", "-Xlinker", "-export_dynamic", "-mmacosx-version-min=13.0",
    *[str(p) for p in sorted(TMP.glob("*.o"))],
    str(SDK / "Library/x86_64/libkmod.a"), "-lcc_kext", "-o", str(binary),
])

# Strict KPI / undefined-symbol gate vs known-booting V30AuditFix + /System/Library/Kernels/kernel + Lilu.kext
v30_undef = {l.strip() for l in run(["/usr/bin/nm", "-u", str(V30_BIN)]).splitlines() if l.strip()}
new_undef = {l.strip() for l in run(["/usr/bin/nm", "-u", str(binary)]).splitlines() if l.strip()}
added_undef = sorted(new_undef - v30_undef)
removed_undef = sorted(v30_undef - new_undef)

kern_syms = {l.split()[-1] for l in run(["/usr/bin/nm", "-gU", "/System/Library/Kernels/kernel"]).splitlines() if len(l.split()) >= 3}
lilu_bin = DEPS / "Lilu.kext/Contents/MacOS/Lilu"
lilu_syms = {l.split()[-1] for l in run(["/usr/bin/nm", "-gU", str(lilu_bin)]).splitlines() if len(l.split()) >= 3}
allowed_extra = {"_IOLockFree"}
unexpected_added = sorted(set(added_undef) - allowed_extra)
missing_in_kern_lilu = sorted(set(added_undef) - kern_syms - lilu_syms)
if unexpected_added or missing_in_kern_lilu:
    raise RuntimeError(f"KPI SYMBOL GATE FAILED: added={added_undef} unexpected={unexpected_added} missing={missing_in_kern_lilu}")

# Also confirm zero non-IOPCIFamily missing symbols across the entire undefined set
iopci_known = {
    "__ZN11IOPCIDevice20extendedConfigRead16Ey",
    "__ZN11IOPCIDevice20extendedConfigRead32Ey",
    "__ZN11IOPCIDevice21extendedConfigWrite16Eyt",
    "__ZN11IOPCIDevice9metaClassE",
}
forbidden_syms = {"_mp_disable_preemption", "_mp_enable_preemption"}
hit_forbidden = sorted(new_undef & forbidden_syms)
if hit_forbidden:
    raise RuntimeError(f"KPI FORBIDDEN SYMBOL GATE FAILED (known panic): {hit_forbidden}")
all_missing = sorted((new_undef - kern_syms - lilu_syms) - iopci_known)
if all_missing:
    raise RuntimeError(f"KPI FULL-SET GATE FAILED: missing={all_missing}")
# Also check against known-booting V31KpiFix binary
v31_bin = WORKSPACE / "253-v31内核KPI符号修复与部署-20261221/kernel/candidate-build/NootedGreenK3502ZAV31KpiFix.kext/Contents/MacOS/NootedGreen"
if v31_bin.is_file():
    v31_undef = {l.strip() for l in run(["/usr/bin/nm", "-u", str(v31_bin)]).splitlines() if l.strip()}
    added_vs_v31 = sorted(new_undef - v31_undef)
    if added_vs_v31:
        raise RuntimeError(f"KPI REGRESSION VS V31KpiFix: added_undef={added_vs_v31}")

run(["/usr/bin/codesign", "-f", "-s", "-", str(OUT)])
run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(OUT)])
warning_count = sum(entry["stderr"].count("warning:") for entry in log)
assert warning_count <= 250, f"Warning budget exceeded: {warning_count}"
uid = re.search(r"UUID: (\S+)", run(["/usr/bin/dwarfdump", "--uuid", str(binary)]))[1]
verify_source_manifest("after")

result = {
    "mode": mode,
    "module_uuid": uid,
    "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
    "info_plist_sha256": hashlib.sha256((C / "Info.plist").read_bytes()).hexdigest(),
    "code_resources_sha256": hashlib.sha256((C / "_CodeSignature/CodeResources").read_bytes()).hexdigest(),
    "kext": str(OUT),
    "source_directory": str(SRC),
    "source_files": len(source_before),
    "warning_count": warning_count,
    "undef_count": len(new_undef),
    "v30_undef_count": len(v30_undef),
    "added_undef_vs_v30": added_undef,
    "removed_undef_vs_v30": removed_undef,
    "kpi_gate_passed": True,
    "source_manifest_unchanged": True,
    "source_manifest_sha256": hashlib.sha256(
        json.dumps(source_before, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest(),
    "installed": False,
    "power_actions": [],
}
(BUILD / "result.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
