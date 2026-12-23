#!/bin/sh
set -eu
clang -arch x86_64 -c tmp/local.s -o tmp/local.o
for mode in O2 ASAN_UBSAN; do
    echo "=== sibling_tail ($mode) ==="
    if [ "$mode" = O2 ]; then
        flags="-O2"
    else
        flags="-O1 -fsanitize=address,undefined -fno-sanitize-recover=all"
    fi
    clang++ -arch x86_64 -std=c++17 -Wall -Wextra -Werror -Isource $flags \
        tests/sibling_tail.cpp tmp/local.o -o tmp/sibling_tail-$mode
    tmp/sibling_tail-$mode
done
