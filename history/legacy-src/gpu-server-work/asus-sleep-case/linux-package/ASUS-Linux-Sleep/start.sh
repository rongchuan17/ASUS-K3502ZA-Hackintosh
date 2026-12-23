#!/usr/bin/env bash
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if ! command -v python3 >/dev/null 2>&1; then
  echo '未找到 Python 3，尚未修改任何设置。请拍下这条提示发回。'
  exit 1
fi
exec python3 "$script_dir/asus-linux-sleep.py" "$@"
