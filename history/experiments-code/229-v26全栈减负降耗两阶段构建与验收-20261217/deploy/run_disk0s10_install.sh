#!/bin/bash
set -euo pipefail
DIR="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/229-v26全栈减负降耗两阶段构建与验收-20261217/deploy"
/usr/bin/python3 "$DIR/deploy_v26_disk0s10.py" install > "$DIR/disk0s10-admin.log" 2> "$DIR/disk0s10-admin.err"
