#!/bin/bash
set -euo pipefail
DIR="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/221-v25去噪日用版与全量收益整合-20261217/部署"
/usr/bin/python3 "$DIR/deploy_v25.py" install > "$DIR/admin.log" 2> "$DIR/admin.err"
