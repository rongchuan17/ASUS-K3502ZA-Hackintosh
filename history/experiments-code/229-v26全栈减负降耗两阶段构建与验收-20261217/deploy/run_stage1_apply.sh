#!/bin/bash
set -euo pipefail
DIR="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/229-v26全栈减负降耗两阶段构建与验收-20261217/deploy"
/usr/bin/python3 "$DIR/stage1_apply_or_rollback.py" apply > "$DIR/stage1-admin.log" 2> "$DIR/stage1-admin.err"
