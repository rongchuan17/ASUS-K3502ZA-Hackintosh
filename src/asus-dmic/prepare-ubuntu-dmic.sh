#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C

if (( EUID != 0 )); then
    echo '请从已安装的 Ubuntu 桌面运行 sudo bash prepare-ubuntu-dmic.sh' >&2
    exit 1
fi

source /etc/os-release
if [[ ${ID:-} != ubuntu || $(findmnt -n -o FSTYPE /) == overlay ]]; then
    echo '这个脚本用于硬盘上已安装的 Ubuntu。' >&2
    exit 1
fi
if ! command -v update-grub >/dev/null || [[ ! -f /boot/grub/grub.cfg ]]; then
    echo '当前 Ubuntu 没有找到 GRUB 配置。' >&2
    exit 1
fi

pci=/sys/bus/pci/devices/0000:00:1f.3
if [[ ! -r $pci/device || $(<"$pci/vendor") != 0x8086 || $(<"$pci/device") != 0x51c8 ]]; then
    echo '未找到 ASUS K3502ZA 测试所需的 8086:51c8 音频控制器。' >&2
    exit 1
fi

action=${1:-install}
case "$action" in
    install|rollback) ;;
    *) echo '用法：sudo bash prepare-ubuntu-dmic.sh [install|rollback]' >&2; exit 2 ;;
esac

flags='snd_sof_pci.ipc_type=0 snd_sof.sof_debug=0xa00 snd_sof.dyndbg=+p snd_sof_intel_hda_common.dyndbg=+p'
directory=/etc/default/grub.d
dropin=$directory/zz-k3502za-dmic-capture.cfg
expected=$(printf '# K3502ZA DMIC diagnostic boot arguments\nGRUB_CMDLINE_LINUX_DEFAULT="${GRUB_CMDLINE_LINUX_DEFAULT:+$GRUB_CMDLINE_LINUX_DEFAULT }%s"\n' "$flags")
if [[ -e $dropin || -L $dropin ]]; then
    if [[ -L $dropin ]] || ! cmp -s "$dropin" <(printf '%s\n' "$expected"); then
        echo "发现同名的自定义配置，请保留并检查 $dropin。" >&2
        exit 1
    fi
    installed=1
else
    installed=0
fi

if [[ $action == rollback && $installed == 0 ]]; then
    echo '麦克风测试启动参数已经移除。'
    exit 0
fi

restore_on_failure() {
    result=$?
    if (( result != 0 && changed )); then
        if (( installed )); then
            printf '%s\n' "$expected" > "$dropin"
        else
            rm -f -- "$dropin"
        fi
        if ! update-grub; then
            echo 'GRUB 配置恢复失败，请保留终端输出。' >&2
        fi
    fi
    exit "$result"
}

changed=0
trap restore_on_failure EXIT
if [[ $action == rollback ]]; then
    rm -- "$dropin"
    changed=1
    update-grub
    echo '已移除测试启动参数，下次启动 Ubuntu 生效。'
    exit 0
fi

if (( ! installed )); then
    install -d -m 0755 "$directory"
    (set -o noclobber; umask 022; printf '%s\n' "$expected" > "$dropin")
    changed=1
fi
update-grub

if ! awk -v flags="$flags" '
    BEGIN { n = split(flags, wanted) }
    $1 == "linux" || $1 == "linuxefi" {
        for (i = 1; i <= n; i++) {
            found = 0
            for (j = 1; j <= NF; j++) {
                if ($j == wanted[i] || $j == "\047" wanted[i] "\047" || $j == "\"" wanted[i] "\"") found = 1
            }
            if (!found) next
        }
        ok = 1
    }
    END { exit !ok }
' /boot/grub/grub.cfg; then
    echo '生成的 GRUB 启动项未包含完整测试参数。' >&2
    exit 1
fi

echo '测试参数已添加。正常重启并再次选择 Ubuntu。'
echo '回到这个文件夹后，运行 sudo bash capture-k3502za-dmic.sh。'
