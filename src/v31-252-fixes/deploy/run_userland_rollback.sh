#!/bin/bash
set -euo pipefail
DIR="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/252-v31独立审计缺陷修复与部署-20261221"
/usr/bin/python3 "$DIR/deploy/install_v31_auditfix_userland.py" rollback > "$DIR/logs/userland-rollback.log" 2> "$DIR/logs/userland-rollback.err"
