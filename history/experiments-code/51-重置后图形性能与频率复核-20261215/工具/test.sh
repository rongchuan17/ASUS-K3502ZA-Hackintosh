#!/bin/bash
set -eu
for src in regression ws;do
 for mode in opt san;do
 args=(-O2)
 if [[ "$mode" == san ]];then args=(-O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all);fi
 echo "$src $mode"
 clang++ -std=c++17 "${args[@]}" 工具/$src.cpp -o 工具/$src-$mode
 工具/$src-$mode
 done
done
