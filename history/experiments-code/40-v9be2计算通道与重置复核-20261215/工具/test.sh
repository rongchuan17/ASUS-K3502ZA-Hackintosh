#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
for mode in fast checked; do
 if [ "$mode" = fast ]; then set -- -O2; else set -- -O1 -fsanitize=address,undefined -fno-sanitize-recover=all; fi
 /usr/bin/clang++ -std=c++17 -Wall -Wextra -Werror "$@" -I ../26-v9be系统级*/候选/kernel-v9be2/source 工具/guard.cpp -o "工具/guard-$mode"
 "工具/guard-$mode" > "证据/$mode.log"
done
cmp 证据/fast.log 证据/checked.log && cat 证据/fast.log
