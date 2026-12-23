#!/bin/bash
# 8b-verify.sh — 0x8B 信箱软件验证的包装与回执(在 Linux 现场运行)。
#
# 依赖: ecw2-8b 二进制(同目录;若缺失,脚本自动用 gcc 编译 ecw2-8b.c)。
# 用法: sudo bash 8b-verify.sh [run_id]
# 回执落本目录 8b-verify-<run_id>-<ts>.txt, 内容: 环境、每轮原始输出、退出码。
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
TOOL="$HERE/ecw2-8b"
RUN_ID="${1:-$(date +%Y%m%d-%H%M%S)}"
TS=$(date +%Y%m%d-%H%M%S)
RECEIPT="$HERE/8b-verify-$RUN_ID-$TS.txt"

[ "$(id -u)" -ne 0 ] && { echo "请用 sudo 运行: sudo bash \"$0\" [run_id]"; exit 1; }
if [ ! -x "$TOOL" ]; then
    echo "== 编译 ecw2-8b =="
    gcc -O2 -o "$TOOL" "$HERE/ecw2-8b.c" || { echo "编译失败(需要 gcc)"; exit 1; }
fi

log() { tee -a "$RECEIPT"; }
{
  echo "# 8b-verify run_id=$RUN_ID ts=$TS"
  echo "# machine: ASUS K3502ZA (Linux)"
  echo "# uname: $(uname -r)"
  echo "# boot_id: $(cat /proc/sys/kernel/random/boot_id 2>/dev/null)"
  echo "# ac_online: $(cat /sys/class/power_supply/*/online 2>/dev/null | tr '\n' ' ')"
  echo
} > "$RECEIPT"

run_step() {
  local name="$1"; shift
  echo "===== STEP $name: $TOOL $* =====" | log
  set -o pipefail
  "$TOOL" "$@" 2>&1 | tee -a "$RECEIPT"
  local rc=$?
  set +o pipefail
  echo "exit=$rc (0=该步符合预期)" | log
  echo | log
}

echo "预检: 确认 AC、无睡眠、无合盖;N2 阳性会让 EC 主循环忙约 2 秒(信箱服务"
echo "期间超时属预期),随后自我恢复。" | log
read -r -p "继续? [y/N] " ans
[ "$ans" = "y" ] || [ "$ans" = "Y" ] || { echo "中止" | log; exit 2; }

run_step N0-state state
run_step N1-neg   neg 0x02
run_step N2-pos   pos 0x03
run_step N3-ctrl  ctrl9a 0x8B
run_step N4-state state

echo "== 回执: $RECEIPT ==" | log
