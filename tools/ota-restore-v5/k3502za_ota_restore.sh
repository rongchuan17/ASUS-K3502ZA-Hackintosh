#!/bin/bash
set -euo pipefail

# ASUS K3502ZA OTA 更新后一键复原脚本 v5.0 (对齐 2026-12-21 v31 基线)
# 覆盖:
#   - libv9mtlinitfix.dylib v4.45     (301bcfb2..., M1 fail-closed 引擎切换 + 懒刷新 RCS->CCS)
#   - libv9hdr10sync.dylib  v4.11     (ca08fdb5..., H1-H4 有界 GPU-done 回调解环 + RenderBox/CALayer/GL 全链路同步)
#   - libv9av1_autoload.dylib v6.2    (36ea10c9..., H1/V2 可重试 VT 注册 + loginwindow 仅放行 hdr10sync)
#   - AppleIntelTGLGraphicsMTLDriver.bundle (含 libxedrv.dylib v30-audit 656e9867..., X1-X3)
#   - XeOpenCL/libCLVMIGCPlugin.dylib (f3fd6d1a..., O1 代理登记表 + 原子回调)
#   - 其余 V9AV1 (h264enc c48c7f6a... / hevcenc 7463d2cc... V1 / ixdec 29116404... V2) / GPU Bundles / xe.bundle (122 项全量 SHA-256)
#   - 自适应 EPP 守护进程 v1.1 (k3502za-epp-daemon 84013c9f...) 与刷新率代理 v1.1 (k3502za-refresh-agent 97765dbc...)
#   - 系统 LaunchDaemons (含 plist 哈希一致校验) 与 macOS 更新锁定
# 默认执行 --dry-run 只读预检；实际写入系统请加 --apply 并使用 sudo。

ACTION="dry-run"
DISABLE_UPDATE=1

for arg in "$@"; do
    case "$arg" in
        --dry-run) ACTION="dry-run" ;;
        --apply)   ACTION="apply" ;;
        --no-update-disable) DISABLE_UPDATE=0 ;;
        -h|--help)
            echo "用法: $0 [--dry-run|--apply] [--no-update-disable]"
            exit 0
            ;;
        *)
            echo "未知参数: $arg" >&2
            exit 2
            ;;
    esac
done

if [[ "$ACTION" == "apply" && $EUID -ne 0 ]]; then
    echo "请使用 sudo 运行实操复原: sudo bash \"$0\" --apply" >&2
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BASELINE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
if [[ "$(basename "$(dirname "$BASELINE_DIR")")" == "07-增量诊断" ]]; then
    ROOT_DIR="$(cd "${BASELINE_DIR}/../.." && pwd)"
else
    ROOT_DIR="$(cd "${BASELINE_DIR}/.." && pwd)"
fi

SYS_SRC="${BASELINE_DIR}/系统安装文件"
SYS_GPU_SRC="${SYS_SRC}/Library/GPUBundles"
SYS_LD_SRC="${SYS_SRC}/Library/LaunchDaemons"
SYS_LIBEXEC_SRC="${SYS_SRC}/usr/local/libexec"
UPDATE_CTRL="${ROOT_DIR}/07-增量诊断/20261206-1818-健康体检-OTA复原与系统更新管控/k3502za_macos_update_control.sh"

XE_SRC="${ROOT_DIR}/07-增量诊断/20261208-1352-灾备闭环-xebundle归档与体检复原清理升级/xe.bundle"
XE_SUMS="${ROOT_DIR}/07-增量诊断/20261208-1352-灾备闭环-xebundle归档与体检复原清理升级/xe_bundle_SHA256SUMS.txt"
XE_DST="/System/Library/Caches/xe.bundle"

DST_GPU="/Library/GPUBundles"
DST_V9="${DST_GPU}/V9AV1"
DST_XEOCL="${DST_GPU}/XeOpenCL"
TS="$(date '+%Y%m%d-%H%M%S')"
NEED_REBOOT=0
NEED_CVMS_FLUSH=0

log() { printf "%s\n" "$1"; }

REQUIRED_SRCS=(
    "${SYS_GPU_SRC}/V9AV1/libv9mtlinitfix.dylib"
    "${SYS_GPU_SRC}/V9AV1/libv9hdr10sync.dylib"
    "${SYS_GPU_SRC}/V9AV1/libv9h264enc.dylib"
    "${SYS_GPU_SRC}/V9AV1/libv9hevcenc.dylib"
    "${SYS_GPU_SRC}/V9AV1/libv9av1_autoload.dylib"
    "${SYS_GPU_SRC}/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib"
    "${SYS_GPU_SRC}/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/AppleIntelTGLGraphicsMTLDriver"
    "${SYS_GPU_SRC}/XeOpenCL/libCLVMIGCPlugin.dylib"
    "${SYS_GPU_SRC}/AppleIntelTGLGraphicsVADriver.bundle/Contents/MacOS/AppleIntelTGLGraphicsVADriver"
    "${SYS_GPU_SRC}/AppleIntelTGLGraphicsGLDriver.bundle/Contents/MacOS/AppleIntelTGLGraphicsGLDriver"
    "${SYS_GPU_SRC}/AppleIntelGraphicsShared.bundle"
    "${SYS_GPU_SRC}/asus-gva-native-v3.enabled"
    "${SYS_LIBEXEC_SRC}/k3502za-epp-daemon"
    "${SYS_LIBEXEC_SRC}/k3502za-refresh-agent"
    "$XE_SRC"
    "$XE_SUMS"
)
for p in "${REQUIRED_SRCS[@]}"; do
    if [[ ! -e "$p" ]]; then
        echo "[ERROR] 缺少源文件: $p" >&2
        exit 1
    fi
done

log "ASUS K3502ZA OTA 复原检查 v5.0 (v31 基线, ${ACTION}) - $(date '+%Y-%m-%d %H:%M:%S %Z')"
log "组件来源: ${SYS_SRC}"

python3 "${SCRIPT_DIR}/verify_files.py" source

install_dylib_atomic() {
    local src="$1"
    local dst_name="$2"
    local dst_dir="${3:-$DST_V9}"
    local dst="${dst_dir}/${dst_name}"
    local bkp="${dst_dir}/.backup-before-ota-restore-${dst_name}"

    local src_h dst_h="MISSING"
    src_h="$(shasum -a 256 "$src" | awk '{print $1}')"
    if [[ -f "$dst" ]]; then
        dst_h="$(shasum -a 256 "$dst" | awk '{print $1}')"
    fi

    if [[ "$dst_h" == "$src_h" ]]; then
        if codesign --verify --strict "$dst" >/dev/null 2>&1; then
            log "  [OK] ${dst_name} SHA-256 与签名一致 (${src_h:0:12}...)"
            return 0
        fi
        log "  [SIGNATURE] ${dst_name} 严格签名校验失败"
    fi

    if [[ "$ACTION" == "dry-run" ]]; then
        if [[ "$dst_h" == "MISSING" ]]; then
            log "  [WILL INSTALL] ${dst} (当前缺失 -> expected=${src_h:0:12}...)"
        else
            log "  [WILL UPDATE]  ${dst} (live=${dst_h:0:12}... -> expected=${src_h:0:12}...)"
        fi
        return 0
    fi

    mkdir -p "$dst_dir"
    chown root:wheel "$dst_dir"
    chmod 755 "$dst_dir"
    if [[ -f "$dst" && ! -f "$bkp" ]]; then
        cp -p "$dst" "$bkp"
    fi
    local tmp="${dst_dir}/.${dst_name}.new"
    install -m 755 -o root -g wheel "$src" "$tmp"
    codesign --verify --strict "$tmp"
    local tmp_h
    tmp_h="$(shasum -a 256 "$tmp" | awk '{print $1}')"
    [[ "$tmp_h" == "$src_h" ]] || { echo "staged hash mismatch: $dst_name" >&2; exit 1; }
    mv -f "$tmp" "$dst"
    codesign --verify --strict "$dst" >/dev/null
    NEED_REBOOT=1
    if [[ "$dst_dir" == "$DST_XEOCL" ]]; then
        NEED_CVMS_FLUSH=1
    fi
    log "  [RESTORED] ${dst} (SHA-256=${tmp_h:0:12}...)"
}

log ""
log "=== 1. 检查/恢复 V9AV1 用户态库 (v4.45-M1 / v4.11-H1-H4 / autoload v6.2 / V1-V2 编解码器) ==="
for f in "${SYS_GPU_SRC}/V9AV1/"*.dylib; do
    install_dylib_atomic "$f" "$(basename "$f")"
done

log ""
log "=== 2. 检查/恢复 /System/Library/Caches/xe.bundle ==="
if python3 "${SCRIPT_DIR}/verify_files.py" live xe.bundle >/dev/null 2>&1; then
    log "  [OK] ${XE_DST} 全量 SHA-256 与归档完全一致"
elif [[ "$ACTION" == "dry-run" ]]; then
    log "  [WILL RESTORE] ${XE_DST}"
else
    xe_tmp="/System/Library/Caches/.xe.bundle.new-${TS}"
    rm -rf "$xe_tmp"
    ditto "$XE_SRC" "$xe_tmp"
    chown -R root:wheel "$xe_tmp"
    chmod -R go-w "$xe_tmp"
    python3 "${SCRIPT_DIR}/verify_files.py" stage xe.bundle "$xe_tmp"
    if [[ -e "$XE_DST" ]]; then
        xe_bkp="/System/Library/Caches/.backup-before-ota-restore-${TS}-xe.bundle"
        mv -f "$XE_DST" "$xe_bkp"
    fi
    mv "$xe_tmp" "$XE_DST"
    python3 "${SCRIPT_DIR}/verify_files.py" live xe.bundle
    log "  [RESTORED] ${XE_DST}"
    NEED_REBOOT=1
fi

log ""
log "=== 3. 检查/恢复 /Library/GPUBundles 核心 GPU 驱动包与 OpenCL 插件 (含 libxedrv v30-audit + XeOpenCL O1) ==="
restore_bundle_if_needed() {
    local name="$1"
    local src="${SYS_GPU_SRC}/${name}"
    local dst="${DST_GPU}/${name}"
    if [[ "$ACTION" == "dry-run" ]]; then
        log "  [WILL RESTORE] ${dst}"
        return 0
    fi
    local tempdir staged bkp
    tempdir="$(mktemp -d "${DST_GPU}/.restore-XXXXXX")"
    staged="${tempdir}/${name}"
    ditto "$src" "$staged"
    chown -R root:wheel "$staged"
    chmod -R go-w "$staged"
    python3 "${SCRIPT_DIR}/verify_files.py" stage "$name" "$staged"
    if [[ "$name" == "AppleIntelTGLGraphicsMTLDriver.bundle" ]]; then
        codesign --verify --deep --strict "$staged"
    fi
    bkp="${tempdir}/previous"
    if [[ -e "$dst" ]]; then mv "$dst" "$bkp"; fi
    mv "$staged" "$dst"
    log "  [RESTORED] ${dst}"
    NEED_REBOOT=1
}

for b in AppleIntelTGLGraphicsMTLDriver.bundle AppleIntelTGLGraphicsVADriver.bundle AppleIntelTGLGraphicsGLDriver.bundle AppleIntelGraphicsShared.bundle; do
    if python3 "${SCRIPT_DIR}/verify_files.py" live "$b" >/dev/null 2>&1; then
        log "  [OK] ${b} 文件清单通过"
    else
        restore_bundle_if_needed "$b"
    fi
done

if cmp -s "${SYS_GPU_SRC}/asus-gva-native-v3.enabled" "${DST_GPU}/asus-gva-native-v3.enabled"; then
    log "  [OK] asus-gva-native-v3.enabled 存在"
elif [[ "$ACTION" == "dry-run" ]]; then
    log "  [WILL RESTORE] ${DST_GPU}/asus-gva-native-v3.enabled"
else
    install -m 644 -o root -g wheel "${SYS_GPU_SRC}/asus-gva-native-v3.enabled" "${DST_GPU}/asus-gva-native-v3.enabled"
    log "  [RESTORED] ${DST_GPU}/asus-gva-native-v3.enabled"
fi

install_dylib_atomic "${SYS_GPU_SRC}/XeOpenCL/libCLVMIGCPlugin.dylib" "libCLVMIGCPlugin.dylib" "${DST_XEOCL}"
if [[ "$ACTION" == "apply" && "$NEED_CVMS_FLUSH" -eq 1 ]]; then
    launchctl kickstart -k system/com.apple.cvmsServ >/dev/null 2>&1 || true
    log "  [CVMS] 已刷新 system/com.apple.cvmsServ 编译器缓存"
fi

log ""
log "=== 4. 检查/恢复自适应 EPP 与刷新率联动工具 (/usr/local/libexec) ==="
for tool in k3502za-epp-daemon k3502za-refresh-agent; do
    src="${SYS_LIBEXEC_SRC}/${tool}"
    dst="/usr/local/libexec/${tool}"
    src_h="$(shasum -a 256 "$src" | awk '{print $1}')"
    dst_h="MISSING"
    [[ -f "$dst" ]] && dst_h="$(shasum -a 256 "$dst" | awk '{print $1}')"
    if [[ "$dst_h" == "$src_h" ]] && codesign --verify --strict "$dst" >/dev/null 2>&1; then
        log "  [OK] ${dst} SHA-256 与签名一致 (${src_h:0:12}...)"
    elif [[ "$ACTION" == "dry-run" ]]; then
        log "  [WILL RESTORE] ${dst} (live=${dst_h:0:12}... -> expected=${src_h:0:12}...)"
    else
        mkdir -p /usr/local/libexec
        install -m 755 -o root -g wheel "$src" "$dst"
        codesign --verify --strict "$dst"
        log "  [RESTORED] ${dst}"
    fi
done

log ""
log "=== 5. 检查系统 LaunchDaemons 加载状态 ==="
for plist in "${SYS_LD_SRC}/"*.plist; do
    bn="$(basename "$plist")"
    label="${bn%.plist}"
    if [[ "$label" == "org.local.asus.shutdown-cleanup" ]]; then
        continue
    fi
    dst_plist="/Library/LaunchDaemons/${bn}"
    src_ph="$(shasum -a 256 "$plist" | awk '{print $1}')"
    dst_ph="MISSING"
    [[ -f "$dst_plist" ]] && dst_ph="$(shasum -a 256 "$dst_plist" | awk '{print $1}')"
    if [[ "$dst_ph" != "$src_ph" ]]; then
        if [[ "$ACTION" == "dry-run" ]]; then
            if [[ "$dst_ph" == "MISSING" ]]; then
                log "  [WILL INSTALL] ${dst_plist}"
            else
                log "  [WILL UPDATE]  ${dst_plist} (live=${dst_ph:0:12}... -> expected=${src_ph:0:12}...)"
            fi
        else
            install -m 644 -o root -g wheel "$plist" "$dst_plist"
            log "  [RESTORED] ${dst_plist}"
        fi
    fi
    if ! launchctl print "system/${label}" >/dev/null 2>&1; then
        if [[ "$ACTION" == "dry-run" ]]; then
            log "  [WILL BOOTSTRAP] system/${label}"
        else
            launchctl bootstrap system "$dst_plist"
            launchctl print "system/${label}" >/dev/null
            log "  [BOOTSTRAPPED] system/${label}"
        fi
    else
        log "  [OK] system/${label} 已加载"
    fi
done

if [[ "$DISABLE_UPDATE" -eq 1 ]]; then
    log ""
    log "=== 6. 系统更新锁定联动 ==="
    if [[ "$ACTION" == "dry-run" ]]; then
        log "  [DRY-RUN] --apply 时将同步执行 ${UPDATE_CTRL} disable"
    else
        bash "${UPDATE_CTRL}" disable
    fi
fi

if [[ "$ACTION" == "apply" ]]; then
    log ""
    log "=== 7. 复原后全量核验 ==="
    python3 "${SCRIPT_DIR}/verify_files.py" live
    if [[ "$NEED_REBOOT" -eq 1 ]]; then
        echo ""
        echo "[重要提示] 本次恢复了 /Library/GPUBundles 或 /System/Library/Caches/xe.bundle，请重启以使所有进程生效。"
    fi
else
    echo ""
    echo "预检完成（未对系统做任何修改）。如需实际执行复原，请运行:"
    echo "  sudo bash \"${SCRIPT_DIR}/k3502za_ota_restore.sh\" --apply"
fi
