#!/bin/bash
set -euo pipefail
DIR="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/253-v31内核KPI符号修复与部署-20261221"
/usr/bin/python3 "$DIR/deploy/deploy_v31kpifix_efi.py" rollback > "$DIR/logs/efi-rollback.log" 2> "$DIR/logs/efi-rollback.err"
