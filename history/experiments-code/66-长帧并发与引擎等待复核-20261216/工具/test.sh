#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
python3 工具/check.py
python3 工具/events.py >证据/events
for flags in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";do
 for t in nine equal regress replay fair burst; do
  echo "$flags $t"
  clang++ -std=c++17 $flags -I候选/Rotate/source 工具/$t.cpp -o 证据/$t
  证据/$t <证据/events
 done
done
