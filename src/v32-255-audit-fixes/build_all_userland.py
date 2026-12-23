#!/usr/bin/env python3
"""Build, sign, verify, and stage all 9 userland GPU components for 255 (V32AuditFix)."""
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WS = ROOT.parent
STAGE = ROOT / "stage"
STAGE.mkdir(exist_ok=True)
BUILD_TMP = ROOT / "build-tmp"
BUILD_TMP.mkdir(exist_ok=True)

SDK = subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip()
COMMON_FLAGS = ["-arch", "x86_64", "-mmacosx-version-min=13.0", "-isysroot", SDK, "-O2", "-fPIC"]


def run(cmd, cwd=None):
    print("+", " ".join(str(x) for x in cmd))
    p = subprocess.run([str(x) for x in cmd], cwd=cwd, capture_output=True, text=True)
    if p.returncode != 0:
        print("STDOUT:", p.stdout)
        print("STDERR:", p.stderr)
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(str(x) for x in cmd)}")
    return p.stdout


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sign_dylib(path: Path, ident: str):
    run(["/usr/bin/codesign", "-f", "-s", "-", "-i", ident, str(path)])
    run(["/usr/bin/codesign", "--verify", "--strict", str(path)])


def build_all():
    # 1. libxedrv.dylib
    xedrv_out = ROOT / "xedrv/libxedrv.dylib"
    run([
        "/usr/bin/clang", *COMMON_FLAGS, "-dynamiclib", "-fno-objc-arc",
        "-I", ROOT / "xedrv/source",
        "-install_name", "/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib",
        ROOT / "xedrv/source/libxedrv_v29.m",
        "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface", "-framework", "CoreFoundation",
        "-o", xedrv_out,
    ])
    sign_dylib(xedrv_out, "com.k3502za.xedrv")

    # Stage AppleIntelTGLGraphicsMTLDriver.bundle (only libxedrv.dylib replaced)
    src_mtl = WS / "252-v31独立审计缺陷修复与部署-20261221/stage/AppleIntelTGLGraphicsMTLDriver.bundle"
    dst_mtl = STAGE / "AppleIntelTGLGraphicsMTLDriver.bundle"
    if dst_mtl.exists():
        shutil.rmtree(dst_mtl)
    shutil.copytree(src_mtl, dst_mtl, symlinks=True)
    shutil.copy2(xedrv_out, dst_mtl / "Contents/MacOS/libxedrv.dylib")
    run(["/usr/bin/codesign", "-f", "-s", "-", str(dst_mtl)])
    run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(dst_mtl)])

    # 2. libCLVMIGCPlugin.dylib (XeOpenCL)
    ocl_out = STAGE / "libCLVMIGCPlugin.dylib"
    run([
        "/usr/bin/clang++", *COMMON_FLAGS, "-std=c++17", "-dynamiclib",
        "-I", ROOT / "opencl/source",
        "-I", ROOT / "xedrv/source",
        "-install_name", "/Library/GPUBundles/XeOpenCL/libCLVMIGCPlugin.dylib",
        ROOT / "opencl/source/xe_clvm_igc_plugin.cpp",
        "-o", ocl_out,
    ])
    sign_dylib(ocl_out, "com.k3502za.xeopencl.libCLVMIGCPlugin")

    # 3. libv9av1_autoload.dylib (v6.4)
    auto_out = STAGE / "libv9av1_autoload.dylib"
    run([
        "/usr/bin/clang", *COMMON_FLAGS, "-dynamiclib",
        "-install_name", "/Library/GPUBundles/V9AV1/libv9av1_autoload.dylib",
        ROOT / "autoload/v9av1_autoload_v6_4.c",
        "-o", auto_out,
    ])
    sign_dylib(auto_out, "com.k3502za.v9av1.libv9av1_autoload")

    # 4. libv9hdr10sync.dylib (v4.13)
    hdr_out = STAGE / "libv9hdr10sync.dylib"
    run([
        "/usr/bin/clang", *COMMON_FLAGS, "-dynamiclib", "-fno-objc-arc",
        "-install_name", "/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib",
        ROOT / "hdr10sync/v9hdr10sync_v4_13.m",
        "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface", "-framework", "CoreFoundation",
        "-o", hdr_out,
    ])
    sign_dylib(hdr_out, "com.k3502za.v9av1.libv9hdr10sync")

    # 5. libv9mtlinitfix.dylib (v4.47 + v9depthfix + v9clearfix)
    mtlfix_out = STAGE / "libv9mtlinitfix.dylib"
    run([
        "/usr/bin/clang", *COMMON_FLAGS, "-dynamiclib", "-fno-objc-arc",
        "-I", ROOT / "mtlinitfix/source",
        "-install_name", "/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",
        ROOT / "mtlinitfix/source/queue-candidate.m",
        "-framework", "Foundation", "-framework", "Metal", "-framework", "IOSurface", "-framework", "CoreFoundation",
        "-o", mtlfix_out,
    ])
    sign_dylib(mtlfix_out, "org.local.k3502za.v9mtlinitfix")

    # 6. libv9h264enc.dylib
    h264_src = ROOT / "encoders/h264-source"
    h264_objs = []
    for f in ["mhw_mi_hwcmd_g12_X.cpp", "mhw_vdbox_mfx_hwcmd_g12_X.cpp", "mhw_vdbox_vdenc_hwcmd_g12_X.cpp"]:
        obj = BUILD_TMP / f"h264_{f}.o"
        run(["/usr/bin/clang++", *COMMON_FLAGS, "-std=c++17", "-I", h264_src, "-I", h264_src / "ref", "-c", h264_src / "ref" / f, "-o", obj])
        h264_objs.append(obj)
    obj = BUILD_TMP / "h264_vdenc.o"
    run(["/usr/bin/clang++", *COMMON_FLAGS, "-std=c++17", "-mavx2", "-I", h264_src, "-I", h264_src / "ref", "-c", h264_src / "v9_h264_vdenc.cpp", "-o", obj])
    h264_objs.append(obj)
    obj = BUILD_TMP / "h264_vcs.o"
    run(["/usr/bin/clang", *COMMON_FLAGS, "-I", h264_src, "-c", h264_src / "v9_vcs.c", "-o", obj])
    h264_objs.append(obj)
    obj = BUILD_TMP / "h264_vt.o"
    run(["/usr/bin/clang", *COMMON_FLAGS, "-I", h264_src, "-I", h264_src / "spi", "-c", h264_src / "v9_h264_vt.c", "-o", obj])
    h264_objs.append(obj)
    h264_out = STAGE / "libv9h264enc.dylib"
    run([
        "/usr/bin/clang++", *COMMON_FLAGS, "-dynamiclib",
        "-install_name", "/Library/GPUBundles/V9AV1/libv9h264enc.dylib",
        *h264_objs,
        "-framework", "CoreFoundation", "-framework", "CoreMedia", "-framework", "CoreVideo",
        "-framework", "VideoToolbox", "-framework", "IOKit",
        "-o", h264_out,
    ])
    sign_dylib(h264_out, "com.k3502za.v9av1.libv9h264enc")

    # 7. libv9hevcenc.dylib
    hevc_src = ROOT / "encoders/hevc-source"
    hevc_objs = []
    for f in ["mhw_mi_hwcmd_g12_X.cpp", "mhw_vdbox_hcp_hwcmd_g12_X.cpp", "mhw_vdbox_vdenc_hwcmd_g12_X.cpp"]:
        obj = BUILD_TMP / f"hevc_{f}.o"
        run(["/usr/bin/clang++", *COMMON_FLAGS, "-std=c++17", "-I", hevc_src, "-I", hevc_src / "ref", "-c", hevc_src / "ref" / f, "-o", obj])
        hevc_objs.append(obj)
    obj = BUILD_TMP / "hevc_vdenc.o"
    run(["/usr/bin/clang++", *COMMON_FLAGS, "-std=c++17", "-mavx2", "-I", hevc_src, "-I", hevc_src / "ref", "-c", hevc_src / "v9_hevc_vdenc.cpp", "-o", obj])
    hevc_objs.append(obj)
    obj = BUILD_TMP / "hevc_vcs.o"
    run(["/usr/bin/clang", *COMMON_FLAGS, "-I", hevc_src, "-c", hevc_src / "v9_vcs.c", "-o", obj])
    hevc_objs.append(obj)
    obj = BUILD_TMP / "hevc_vt.o"
    run(["/usr/bin/clang", *COMMON_FLAGS, "-I", hevc_src, "-I", hevc_src / "spi", "-c", hevc_src / "v9_hevc_vt.c", "-o", obj])
    hevc_objs.append(obj)
    hevc_out = STAGE / "libv9hevcenc.dylib"
    run([
        "/usr/bin/clang++", *COMMON_FLAGS, "-dynamiclib",
        "-install_name", "/Library/GPUBundles/V9AV1/libv9hevcenc.dylib",
        *hevc_objs,
        "-framework", "CoreFoundation", "-framework", "CoreMedia", "-framework", "CoreVideo",
        "-framework", "VideoToolbox", "-framework", "IOKit",
        "-o", hevc_out,
    ])
    sign_dylib(hevc_out, "com.k3502za.v9av1.libv9hevcenc")

    # 8. libixdec_10bit.dylib
    ix_src = ROOT / "ixdec/source"
    ix_inc = ROOT / "ixdec/ffmpeg-include"
    ix_out = STAGE / "libixdec_10bit.dylib"
    run([
        "/usr/bin/clang", *COMMON_FLAGS, "-dynamiclib",
        "-I", ix_src, "-I", ix_inc, "-I", ROOT / "vulkan/vulkan-headers/include",
        "-L", "/Library/GPUBundles/V9AV1",
        "-install_name", "@rpath/libixdec_10bit.dylib",
        "-Wl,-rpath,@loader_path", "-Wl,-rpath,/Library/GPUBundles/V9AV1",
        ix_src / "ixdec_vt.c",
        "-lavcodec.62", "-lavutil.60",
        "-framework", "CoreFoundation", "-framework", "CoreMedia", "-framework", "CoreVideo", "-framework", "VideoToolbox",
        "-o", ix_out,
    ])
    sign_dylib(ix_out, "com.k3502za.v9av1.libixdec_10bit")

    # 9. libv9vulkan_av1.dylib
    vk_src = ROOT / "vulkan"
    vk_inc = vk_src / "vulkan-headers/include"
    vk_objs = []
    for f in ["mhw_mi_hwcmd_g12_X.cpp", "mhw_vdbox_avp_hwcmd_g12_X.cpp", "mhw_vdbox_hcp_hwcmd_g12_X.cpp", "mhw_vdbox_vdenc_hwcmd_g12_X.cpp"]:
        obj = BUILD_TMP / f"vk_{f}.o"
        run(["/usr/bin/clang++", *COMMON_FLAGS, "-std=c++17", "-I", vk_src, "-I", vk_src / "ref", "-I", vk_inc, "-c", vk_src / "ref" / f, "-o", obj])
        vk_objs.append(obj)
    for f in ["v9_avp_gen12.cpp", "v9_hcp_vp9_gen12.cpp", "v9_vk_icd.cpp"]:
        obj = BUILD_TMP / f"vk_{f}.o"
        run(["/usr/bin/clang++", *COMMON_FLAGS, "-std=c++17", "-mavx2", "-I", vk_src, "-I", vk_src / "ref", "-I", vk_inc, "-c", vk_src / f, "-o", obj])
        vk_objs.append(obj)
    obj = BUILD_TMP / "vk_vcs.o"
    run(["/usr/bin/clang", *COMMON_FLAGS, "-I", vk_src, "-c", vk_src / "v9_vcs.c", "-o", obj])
    vk_objs.append(obj)
    vk_out = STAGE / "libv9vulkan_av1.dylib"
    run([
        "/usr/bin/clang++", *COMMON_FLAGS, "-dynamiclib",
        "-F", "/System/Library/PrivateFrameworks",
        "-install_name", "@rpath/libv9vulkan_av1.dylib",
        *vk_objs,
        "-framework", "IOKit", "-framework", "CoreFoundation", "-framework", "IOSurface", "-framework", "IOAccelerator",
        "-o", vk_out,
    ])
    sign_dylib(vk_out, "com.k3502za.v9av1.libv9vulkan_av1")

    # Manifest
    targets = {
        "libv9hdr10sync.dylib": "/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib",
        "libv9av1_autoload.dylib": "/Library/GPUBundles/V9AV1/libv9av1_autoload.dylib",
        "libv9mtlinitfix.dylib": "/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",
        "libCLVMIGCPlugin.dylib": "/Library/GPUBundles/XeOpenCL/libCLVMIGCPlugin.dylib",
        "libv9h264enc.dylib": "/Library/GPUBundles/V9AV1/libv9h264enc.dylib",
        "libv9hevcenc.dylib": "/Library/GPUBundles/V9AV1/libv9hevcenc.dylib",
        "libixdec_10bit.dylib": "/Library/GPUBundles/V9AV1/libixdec_10bit.dylib",
        "libv9vulkan_av1.dylib": "/Library/GPUBundles/V9AV1/libv9vulkan_av1.dylib",
    }
    manifest = {"userland": {}, "kernel": {}}
    for name, dst in targets.items():
        fp = STAGE / name
        manifest["userland"][name] = {
            "stage": str(fp),
            "target": dst,
            "size": fp.stat().st_size,
            "sha256": sha256_file(fp),
        }
    manifest["userland"]["AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib"] = {
        "stage": str(dst_mtl / "Contents/MacOS/libxedrv.dylib"),
        "target": "/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib",
        "size": (dst_mtl / "Contents/MacOS/libxedrv.dylib").stat().st_size,
        "sha256": sha256_file(dst_mtl / "Contents/MacOS/libxedrv.dylib"),
    }
    kres = json.loads((ROOT / "kernel/candidate-build/result.json").read_text())
    manifest["kernel"] = {
        "kext": kres["kext"],
        "module_uuid": kres["module_uuid"],
        "sha256": kres["sha256"],
        "warning_count": kres["warning_count"],
        "kpi_gate_passed": kres["kpi_gate_passed"],
    }
    (STAGE / "stage_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print("\nALL 9 USERLAND COMPONENTS + KERNEL STAGED SUCCESSFULLY!")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    build_all()
