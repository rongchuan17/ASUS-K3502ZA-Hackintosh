#!/bin/bash
# install-ubuntu-script.sh — 在 macOS 上以 sudo 运行。
# 作用：
#   1) 挂载内置磁盘的三个 ESP（disk0s1 / disk0s5 / disk0s8）
#   2) 找出包含 EFI/ubuntu 的那个
#   3) 把 cmos-dump.py 复制到该 ESP 的 EFI/ubuntu/ 下
#   4) 打印 OpenCore 启动项需要的 GUID / offset
# 只写 EFI/ubuntu/cmos-dump.py 一个文件，不动其它内容。

set -u
SRC="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/audit-20261107/cmos-dump.py"
FOUND=0

if [ "$(id -u)" -ne 0 ]; then
    echo "请用 sudo 运行：sudo bash \"$0\""
    exit 1
fi
if [ ! -f "$SRC" ]; then
    echo "找不到源文件：$SRC"
    exit 1
fi

for d in disk0s1 disk0s5 disk0s8; do
    echo "=== $d ==="
    diskutil mount "$d" >/dev/null 2>&1
    mnt=$(diskutil info "$d" | awk -F': *' '/Mount Point/{print $2}')
    if [ -z "$mnt" ] || [ ! -d "$mnt" ]; then
        echo "  挂载失败（跳过）"
        continue
    fi
    echo "  mount: $mnt"

    if [ -d "$mnt/EFI" ]; then
        echo "  EFI 下的目录："
        find "$mnt/EFI" -maxdepth 1 -mindepth 1 -type d 2>/dev/null | sed 's|.*/EFI/|    EFI/|'
    fi

    if [ -d "$mnt/EFI/ubuntu" ]; then
        echo "  >>> 找到 EFI/ubuntu"
        ls -1 "$mnt/EFI/ubuntu" | sed 's/^/    /'
        cp "$SRC" "$mnt/EFI/ubuntu/cmos-dump.py"
        chmod 755 "$mnt/EFI/ubuntu/cmos-dump.py"
        sync
        echo "  已复制：$mnt/EFI/ubuntu/cmos-dump.py"
        echo "  Ubuntu 启动后路径：/boot/efi/EFI/ubuntu/cmos-dump.py"
        FOUND=1
    fi

    guid=$(diskutil info "$d" | awk -F': *' '/Disk \/ Partition UUID/{print $2}')
    off=$(diskutil info "$d" | awk -F'[ (]' '/Partition Offset/{print $2}')
    size=$(diskutil info "$d" | awk -F'[ (]' '/Disk Size/{print $2}')
    echo "  GUID=$guid offset_bytes=$off size_bytes=$size"
done

echo
if [ "$FOUND" -eq 0 ]; then
    echo "!! 三个 ESP 里都没有 EFI/ubuntu"
    echo "   请把上面各 EFI 目录的列表发回来，我再判断 Ubuntu 的引导文件在哪。"
else
    echo "完成。请把上面的 GUID / offset / EFI/ubuntu 文件列表发回来，用于 OpenCore 启动项。"
fi
