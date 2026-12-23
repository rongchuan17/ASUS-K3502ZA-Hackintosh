#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
python3 工具/wrapper.py
for flags in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all"; do
 clang++ -std=c++17 $flags -I候选/bcs/source 证据/wrapper.cpp -o 证据/wrapper
 证据/wrapper
done
