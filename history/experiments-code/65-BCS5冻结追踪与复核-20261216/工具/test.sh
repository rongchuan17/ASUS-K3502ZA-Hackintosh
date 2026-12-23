#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
python3 工具/check.py
python3 工具/events.py >证据/events
for flags in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all"; do
 for t in regress replay; do
  clang++ -std=c++17 $flags -I候选/bcs/source 工具/$t.cpp -o 证据/$t
  证据/$t <证据/events
 done
done
bash 工具/wrapper.sh
python3 -B 工具/verify.py
python3 工具/pub.py
