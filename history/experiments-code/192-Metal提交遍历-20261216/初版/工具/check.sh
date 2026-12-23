#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
for v in 1; do
 src=候选/source
 if [ "$v" = 0 ]; then src=$(echo ../44*/候选/metal-v430/source); fi
 mkdir -p 证据/facts$v
 for f in "$src"/*.m;do
  sed 's/__attribute__((constructor))//g; /static void wait_queue_inflight(/i\
static int checks=0;
  /bool conflict=queue_conflict_locked(q,mask,any,before);/i\
        __atomic_fetch_add(\&checks,1,__ATOMIC_RELAXED);
  ' "$f" >证据/facts$v/"$(basename "$f")"
 done
 cat 工具/original.inc >证据/facts$v/original.inc; cat 工具/check.inc >>证据/facts$v/queue-candidate.m
 for mode in opt san; do
  flags=-O2
  if [ "$mode" = san ];then flags="-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";fi
  bin=证据/facts$v/$mode
  clang $flags -DLANE=$v -fblocks -fno-objc-arc -fobjc-weak -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation 证据/facts$v/queue-candidate.m -o "$bin"
  "$bin" >"$bin.log"
 done
done
