#!/bin/bash
set -euo pipefail
DIR="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/238-TGL-Compute-ADDC与首派发刷新修复-20261218/deploy"
/usr/bin/python3 "$DIR/apply_or_rollback_xe_v29.py" apply > "$DIR/xe-v29-admin.log" 2> "$DIR/xe-v29-admin.err"
