#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
for name in guards reset; do
 for mode in opt san;do
  flags=(-O2)
  if [[ $mode == san ]];then flags=(-O1 -fsanitize=address,undefined -fno-sanitize-recover=all);fi
  echo "$name $mode"
  clang++ -std=c++17 "${flags[@]}" -I候选/kernel-v9bf2-csb3/source 工具/$name.cpp -o 工具/$name-$mode
  工具/$name-$mode
 done
done
python3 工具/rescue_test.py
python3 -B 工具/verify33.py
python3 工具/test.py >证据/tests.log
python3 工具/bench.py >证据/bench.log
python3 工具/check.py >证据/check.log
echo 'PASS all'
