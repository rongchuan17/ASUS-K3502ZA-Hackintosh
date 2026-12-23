#!/usr/bin/env python3
"""Build macOS native FocalTech FT9366 (2808:a658) fingerprint stack:
  - build/ft9366ctl         CLI tool (probe, capture, enroll, verify, list, delete)
  - build/pam_ft9366.so     Native macOS PAM module for sudo fingerprint auth
  - build/ASUS指纹解锁.app  Menu-bar lock-screen unlock & verification helper

Zero third-party dependencies: uses macOS built-in IOKit/usb/IOUSBLib.h +
pure-C FT9366 matcher/protocol adapted from ilyamiro/ft9366-fingerprint (LGPL-2.1).
"""
from pathlib import Path
import ctypes
import plistlib
import shutil
import subprocess
import sys

BASE = Path(__file__).resolve().parent
SRC = BASE / "src"
OUT = BASE / "build"
OUT.mkdir(exist_ok=True)

APP_NAME = "ASUS指纹解锁"
APP_ID = "org.local.asus.ft9366-unlock.app"


def run(argv):
    p = subprocess.run([str(a) for a in argv], capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr or p.stdout)
    return p.stdout


CFLAGS = [
    "-arch", "x86_64",
    "-std=c11",
    "-O2",
    "-Wall", "-Wextra",
    "-Wno-deprecated-declarations",
    "-I", str(SRC),
]

# 1. CLI tool: ft9366ctl
run([
    "clang", *CFLAGS,
    SRC / "ft9366_match.c",
    SRC / "ft9366_macos.c",
    SRC / "ft9366ctl.c",
    "-lm",
    "-framework", "IOKit",
    "-framework", "CoreFoundation",
    "-o", OUT / "ft9366ctl",
])
run(["codesign", "--force", "--sign", "-", OUT / "ft9366ctl"])

# 2. PAM module: pam_ft9366.so
run([
    "clang", *CFLAGS,
    "-fPIC", "-bundle",
    SRC / "ft9366_match.c",
    SRC / "ft9366_macos.c",
    SRC / "pam_ft9366.c",
    "-lpam", "-lm",
    "-framework", "IOKit",
    "-framework", "CoreFoundation",
    "-o", OUT / "pam_ft9366.so",
])
run(["codesign", "--force", "--sign", "-", OUT / "pam_ft9366.so"])

# Verify PAM module exports pam_sm_authenticate via dlopen
lib = ctypes.CDLL(str(OUT / "pam_ft9366.so"))
assert hasattr(lib, "pam_sm_authenticate"), "pam_sm_authenticate symbol missing"
assert hasattr(lib, "pam_sm_setcred"), "pam_sm_setcred symbol missing"
print("PASS: pam_ft9366.so loaded cleanly and exports pam_sm_authenticate.")

# 3. Menu-bar unlock helper: ASUS指纹解锁.app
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
    "CFBundleShortVersionString": "1.0.0",
    "CFBundleVersion": "1.0.0",
    "LSMinimumSystemVersion": "13.0",
    "LSUIElement": True,
    "NSHighResolutionCapable": True,
}
(APP_CONTENTS / "Info.plist").write_bytes(plistlib.dumps(APP_INFO))

MFLAGS = [
    "-arch", "x86_64",
    "-fobjc-arc",
    "-O2",
    "-Wall", "-Wextra",
    "-Wno-deprecated-declarations",
    "-I", str(SRC),
]
# Compile C core objects first, then link with ObjC app
run(["clang", *CFLAGS, "-c", SRC / "ft9366_match.c", "-o", OUT / "ft9366_match.o"])
run(["clang", *CFLAGS, "-c", SRC / "ft9366_macos.c", "-o", OUT / "ft9366_macos.o"])
run([
    "clang", *MFLAGS,
    SRC / "ft9366_unlock_app.m",
    OUT / "ft9366_match.o",
    OUT / "ft9366_macos.o",
    "-lm",
    "-framework", "Cocoa",
    "-framework", "ApplicationServices",
    "-framework", "Security",
    "-framework", "IOKit",
    "-framework", "CoreFoundation",
    "-o", APP_BIN,
])
run(["codesign", "--force", "--deep", "--sign", "-", APP_BUNDLE])
run(["codesign", "--verify", "--strict", "--verbose=2", APP_BUNDLE])

# Self-tests
print(run([OUT / "ft9366ctl", "--self-test"]).strip())
print(run([APP_BIN, "--self-test"]).strip())
# Dedicated system prelogin components; installation remains explicit.
run([sys.executable, BASE / "prelogin" / "build.py"])
print("Built all targets cleanly.")
