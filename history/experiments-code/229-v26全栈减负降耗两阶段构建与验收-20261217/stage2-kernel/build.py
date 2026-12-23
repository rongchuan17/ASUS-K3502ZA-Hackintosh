"""Build clean de-noised & power-lean v26 daily-driver candidate kext:
v25 (v9bf3 + BCS5 + CTX2) + A1 (opt-in BCS/CSB/TaskLink trace) + A2 (K2 RCS-only & busy-gated 1500 MHz + 450 MHz idle decay + raw tick accounting)
+ A3 (CTX2 clflush + valid-slot fast-path in IGHardwareContextwithOptions) + A4 (strip dead 20Hz/flip MMIO, idle timer backoff, opt-in cursor diag, cached boot-args)
+ A7 (fw_grace_ms=10) + B2 (cached HWP MSRs 0x770/0x771, release build without -DDEBUG=1)."""
from pathlib import Path
import json, plistlib, re, subprocess, hashlib, os, argparse

parser = argparse.ArgumentParser()
parser.add_argument("--out-dir", default="candidate-build")
parser.add_argument("--kext-name", default="NootedGreenK3502ZAV26Clean.kext")
args = parser.parse_args()

ROOT = Path(__file__).resolve().parent
mode = "candidate"
SRC = ROOT / "source"
WORKSPACE = ROOT.parents[1]
DEPS = WORKSPACE / "04-原始工程快照/02-ChatGPT服务器工程/work/asus-upgrade-latest/build/deps"
SDK = DEPS / "MacKernelSDK"
LILU = DEPS / "Lilu.kext/Contents/Resources"
assert SDK.is_dir() and LILU.is_dir(), f"Missing pinned deps under {DEPS}"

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
    "MODULE_VERSION": "1.0.0",
    "CURRENT_PROJECT_VERSION": "1.0.0",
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
    '__attribute__((visibility("default"))) KMOD_EXPLICIT_DECL(com.StezzaPilot.NootedGreen,"1.0.0",NootedGreen_kern_start,NootedGreen_kern_stop)\n'
    '__private_extern__ kmod_start_func_t *_realmain=0;\n'
    '__private_extern__ kmod_stop_func_t *_antimain=0;\n'
    '__private_extern__ int _kext_apple_cc=__APPLE_CC__;\n'
)

flags = [
    "-arch", "x86_64", "-mkernel", "-nostdinc", "-fno-builtin", "-fno-common",
    "-fno-stack-protector", "-mmacosx-version-min=13.0", "-mmmx", "-msse", "-msse2",
    "-DKERNEL", "-DKERNEL_PRIVATE", "-DDRIVER_PRIVATE", "-DAPPLE", "-DNeXT",
    "-DPRODUCT_NAME=NootedGreen",
    "-DMODULE_VERSION=1.0.0", "-isystem", str(SDK / "Headers"), "-I" + str(LILU),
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
run(["/usr/bin/codesign", "-f", "-s", "-", str(OUT)])
run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(OUT)])
warning_count = sum(entry["stderr"].count("warning:") for entry in log)
uid = re.search(r"UUID: (\S+)", run(["/usr/bin/dwarfdump", "--uuid", str(binary)]))[1]
verify_source_manifest("after")

result = {
    "mode": mode,
    "module_uuid": uid,
    "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
    "kext": str(OUT),
    "source_directory": str(SRC),
    "source_files": len(source_before),
    "warning_count": warning_count,
    "source_manifest_unchanged": True,
    "source_manifest_sha256": hashlib.sha256(
        json.dumps(source_before, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest(),
    "source_manifests": [
        "source-manifest-before.json",
        "source-manifest-compiled.json",
        "source-manifest-after.json",
    ],
    "installed": False,
    "power_actions": [],
}
(BUILD / "result.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
