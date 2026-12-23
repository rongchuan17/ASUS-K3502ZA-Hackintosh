#!/usr/bin/env python3
"""Build K3502ZABacklight.kext + kblctl + kbl_helper + ASUS键盘背光.app + kbl_keytest.

Usage:
  python3 build.py                  # full build (kext + userspace)
  python3 build.py --userspace-only # userspace tools & .app only (no MacKernelSDK needed)

Never downloads, never loads a driver, never touches the EFI.
"""
from pathlib import Path
import hashlib
import json
import plistlib
import shutil
import subprocess
import sys

BASE = Path(__file__).resolve().parent
OUT = BASE / "build"
OUT.mkdir(exist_ok=True)
USERSPACE_ONLY = "--userspace-only" in sys.argv[1:]

NAME = "K3502ZABacklight"
IDENTIFIER = "org.local.asus.K3502ZABacklight"
APP_NAME = "ASUS键盘背光"
APP_ID = "org.local.asus.k3502za-backlight.app"

LOG = []


def run(argv):
    p = subprocess.run([str(a) for a in argv], capture_output=True, text=True)
    LOG.append({"argv": [str(a) for a in argv], "exit": p.returncode,
                "stdout": p.stdout, "stderr": p.stderr})
    (OUT / "build-log.json").write_text(json.dumps(LOG, indent=2) + "\n")
    if p.returncode:
        raise RuntimeError(p.stderr or p.stdout)
    return p.stdout


for stale in ("build-log.json", "sha256.json", "kbl_helper", "kblctl", "kbl_keytest"):
    try:
        (OUT / stale).unlink()
    except FileNotFoundError:
        pass

BUNDLE = OUT / (NAME + ".kext")
if not USERSPACE_ONLY:
    SDK_CANDIDATES = [
        Path("/Users/a123456/Documents/ChatGPT/服务器/work/asus-upgrade-latest/build/deps/MacKernelSDK"),
        Path.home() / "Documents/ChatGPT/服务器/work/asus-upgrade-latest/build/deps/MacKernelSDK",
        Path("/Users/a123456/Downloads/ASUS-IrisXe-v2.3.1/build/deps/MacKernelSDK"),
        Path("/Users/a123456/Downloads/Hackintosh-XPS13Plus-IrisXe-Tahoe-main/build/deps/MacKernelSDK"),
        Path("/Users/a123456/ASUS-IrisXe-v2/build/deps/MacKernelSDK"),
    ]
    SDK = next((c for c in SDK_CANDIDATES if (c / "Headers/IOKit/acpi/IOACPIPlatformDevice.h").is_file()), None)
    if SDK is None:
        raise SystemExit("MacKernelSDK not found; pass --userspace-only or verify SDK path")

    for stale in ("info.o", "driver.o", "info.c"):
        try:
            (OUT / stale).unlink()
        except FileNotFoundError:
            pass

    CONTENTS = BUNDLE / "Contents"
    (CONTENTS / "MacOS").mkdir(parents=True, exist_ok=True)

    INFO = {
        "CFBundleDevelopmentRegion": "en",
        "CFBundleExecutable": NAME,
        "CFBundleIdentifier": IDENTIFIER,
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": NAME,
        "CFBundlePackageType": "KEXT",
        "CFBundleShortVersionString": "1.0.1",
        "CFBundleVersion": "1.0.1",
        "OSBundleCompatibleVersion": "1.0.0",
        "OSBundleRequired": "Root",
        "IOKitPersonalities": {NAME: {
            "CFBundleIdentifier": IDENTIFIER,
            "IOClass": NAME,
            "IOMatchCategory": NAME,
            "IOProviderClass": "IOACPIPlatformDevice",
            "IONameMatch": "PNP0C14",
            "IOPropertyMatch": {"_UID": "ATK"},
            "IOProbeScore": 500,
        }},
        "OSBundleLibraries": {
            "com.apple.iokit.IOACPIFamily": "1.0.1",
            **{f"com.apple.kpi.{n}": "10.0.0" for n in ("bsd", "iokit", "libkern", "mach", "unsupported")},
        },
    }
    (CONTENTS / "Info.plist").write_bytes(plistlib.dumps(INFO))

    (OUT / "info.c").write_text(
        '#include <mach/mach_types.h>\n'
        'extern kern_return_t _start(kmod_info_t *, void *);\n'
        'extern kern_return_t _stop(kmod_info_t *, void *);\n'
        'extern kern_return_t K3502ZABacklight_start(kmod_info_t *, void *);\n'
        'extern kern_return_t K3502ZABacklight_stop(kmod_info_t *, void *);\n'
        '__attribute__((visibility("default"))) '
        'KMOD_EXPLICIT_DECL(org.local.asus.K3502ZABacklight, "1.0.1", _start, _stop)\n'
        '__private_extern__ kmod_start_func_t *_realmain = K3502ZABacklight_start;\n'
        '__private_extern__ kmod_stop_func_t *_antimain = K3502ZABacklight_stop;\n'
        '__private_extern__ int _kext_apple_cc = __APPLE_CC__;\n'
    )

    KFLAGS = ["-arch", "x86_64", "-mkernel", "-nostdinc", "-fno-builtin", "-fno-common",
              "-fno-stack-protector", "-mmacosx-version-min=13.0", "-DKERNEL", "-DKERNEL_PRIVATE",
              "-DDRIVER_PRIVATE", "-DAPPLE", "-DNeXT", "-isystem", SDK / "Headers", "-O2", "-g",
              "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter", "-Wno-deprecated-declarations",
              "-Wno-inconsistent-missing-override"]

    run(["clang", *KFLAGS, "-c", OUT / "info.c", "-o", OUT / "info.o"])
    run(["clang++", *KFLAGS, "-std=c++17", "-nostdinc++", "-fno-exceptions", "-fno-rtti",
         "-fapple-kext", "-c", BASE / "src/K3502ZABacklight.cpp", "-o", OUT / "driver.o"])
    run(["clang++", "-arch", "x86_64", "-mkernel", "-nostdlib", "-static", "-Xlinker", "-kext",
         "-Xlinker", "-export_dynamic", "-mmacosx-version-min=13.0",
         OUT / "info.o", OUT / "driver.o", SDK / "Library/x86_64/libkmod.a", "-lcc_kext",
         "-o", CONTENTS / "MacOS" / NAME])
    run(["codesign", "--force", "--sign", "-", BUNDLE])
    run(["codesign", "--verify", "--strict", "--verbose=2", BUNDLE])

# Userspace: kblctl
UFLAGS = ["-arch", "x86_64", "-std=c11", "-Wall", "-Wextra", "-Werror",
          "-Wno-deprecated-declarations", "-O2",
          "-framework", "IOKit", "-framework", "CoreFoundation"]
run(["clang", *UFLAGS, BASE / "src/kblctl.c", "-o", OUT / "kblctl"])
run(["codesign", "--force", "--sign", "-", OUT / "kblctl"])

# Userspace: kbl_helper (true root LaunchDaemon)
HFLAGS = ["-arch", "x86_64", "-fobjc-arc", "-Wall", "-Wextra", "-Werror",
          "-Wno-deprecated-declarations", "-O2",
          "-framework", "IOKit", "-framework", "CoreFoundation",
          "-framework", "Foundation"]
run(["clang", *HFLAGS, BASE / "src/kbl_helper.m", "-o", OUT / "kbl_helper"])
run(["codesign", "--force", "--sign", "-", OUT / "kbl_helper"])

# Userspace: ASUS键盘背光.app (menu-bar accessory app with active CGEventTap)
APP_BUNDLE = OUT / f"{APP_NAME}.app"
if APP_BUNDLE.exists():
    shutil.rmtree(APP_BUNDLE)
APP_CONTENTS = APP_BUNDLE / "Contents"
APP_MACOS = APP_CONTENTS / "MacOS"
APP_MACOS.mkdir(parents=True, exist_ok=True)
APP_BIN = APP_MACOS / APP_NAME

APP_INFO = {
    "CFBundleDevelopmentRegion": "zh_CN",
    "CFBundleDisplayName": APP_NAME,
    "CFBundleExecutable": APP_NAME,
    "CFBundleIdentifier": APP_ID,
    "CFBundleInfoDictionaryVersion": "6.0",
    "CFBundleName": APP_NAME,
    "CFBundlePackageType": "APPL",
    "CFBundleShortVersionString": "1.1.0",
    "CFBundleVersion": "1.1.0",
    "LSMinimumSystemVersion": "13.0",
    "LSUIElement": True,
    "NSHighResolutionCapable": True,
}
(APP_CONTENTS / "Info.plist").write_bytes(plistlib.dumps(APP_INFO))

MFLAGS = ["-arch", "x86_64", "-fobjc-arc", "-Wall", "-Wextra", "-Werror",
          "-Wno-deprecated-declarations", "-O2",
          "-framework", "Cocoa", "-framework", "ApplicationServices"]
run(["clang", *MFLAGS, BASE / "src/kbl_app.m", "-o", APP_BIN])
run(["codesign", "--force", "--deep", "--sign", "-", APP_BUNDLE])
run(["codesign", "--verify", "--strict", "--verbose=2", APP_BUNDLE])

# Userspace: kbl_keytest (diagnostic)
KTEST_FLAGS = ["-arch", "x86_64", "-fobjc-arc", "-Wall", "-Wextra", "-Werror",
               "-Wno-deprecated-declarations", "-O2",
               "-framework", "IOKit", "-framework", "CoreFoundation",
               "-framework", "AppKit"]
run(["clang", *KTEST_FLAGS, BASE / "src/kbl_keytest.m", "-o", OUT / "kbl_keytest"])
run(["codesign", "--force", "--sign", "-", OUT / "kbl_keytest"])

# Offline self-test of key filtering and state machine
print(run([APP_BIN, "--self-test"]).strip())
print(run([OUT / "kblctl", "--help"]).strip())
if not USERSPACE_ONLY and BUNDLE.exists():
    print(run(["dwarfdump", "--uuid", BUNDLE / "Contents/MacOS" / NAME]).strip())

files = [OUT / "kblctl", OUT / "kbl_helper", OUT / "kbl_keytest", *APP_BUNDLE.rglob("*")]
if BUNDLE.exists():
    files.extend(BUNDLE.rglob("*"))
manifest = {str(p.relative_to(BASE)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(set(files)) if p.is_file()}
(OUT / "sha256.json").write_text(json.dumps(manifest, indent=2) + "\n")
print("Built and signed; no driver loaded, no EFI modified.")
