#!/bin/bash
set -euo pipefail
DIR="/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/239-TGL-OpenCL编译器插件与执行修复-20261218/deploy"
/usr/bin/python3 "$DIR/apply_or_rollback_xe_opencl.py" flush-cvms > "$DIR/xe-opencl-flush.log" 2> "$DIR/xe-opencl-flush.err"
