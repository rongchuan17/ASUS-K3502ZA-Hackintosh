#!/bin/bash
set -eu
cd "$(dirname "$0")"
for src in ../56-*/候选/rcs/source ../66-*/候选/Rotate/source;do
 for flags in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";do
  echo "$src $flags"
  clang++ -std=c++17 $flags -I"$src" tail.cpp -o tail
  ./tail
 done
done
