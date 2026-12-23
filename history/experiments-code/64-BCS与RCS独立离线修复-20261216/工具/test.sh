#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
python3 工具/events.py >证据/events
for mode in opt san; do
 flags="-O2"
 if [ "$mode" = san ]; then flags="-O1 -fsanitize=address,undefined -fno-sanitize-recover=all"; fi
 for variant in bcs rcs1 rcs rcs3; do
  src=候选/$variant/source
  tests="regress fair empty burst"
  if [ "$variant" = rcs3 ]; then tests="$tests equal"; fi
  if [ "$variant" = rcs1 ]; then src=$(echo ../56-*/候选/rcs/source); fi
  if [ "$variant" = bcs ]; then tests="regress replay"; fi
  for t in $tests; do
   echo "$mode $variant $t"
   bin=证据/$variant-$mode-$t
   clang++ -std=c++17 $flags -I"$src" 工具/$t.cpp -o "$bin"
   "$bin" <证据/events
  done
 done
done
