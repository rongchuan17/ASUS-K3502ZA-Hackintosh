#!/bin/bash
# 在 ASUS K3502ZA 的 Linux 上运行：抓 PM1/SMI/GPE/WDT 写 + EC 端口/共享内存 +
# 睡前/睡后 EC io 镜像，然后进入一次 deep S3。请用此前成功的方式唤醒。
set -euo pipefail
if [[ $(uname -s) != Linux || $(id -u) -ne 0 ]]; then
    echo '请在 ASUS Linux 上以 root 运行：sudo bash run.sh' >&2
    exit 1
fi
BASE=$(cd -- "$(dirname -- "$0")" && pwd -P)
echo '本脚本会：'
echo '  1) 只读采集当前 EC/ACPI 状态；'
echo '  2) 启用 tracefs/dynamic_debug 抓 PMIO 与 EC 写；'
echo '  3) 进入一次 deep S3；'
echo '  4) 约 30 秒后请你用电源键唤醒；'
echo '  5) 打包结果到本目录。'
echo
read -r -p '输入 YES 继续（任何其他输入取消）： ' ans
[[ "$ans" == YES ]] || { echo '已取消，未做任何动作。'; exit 0; }
bash "$BASE/asus-ec-trace.sh" --deep-sleep --pmio
