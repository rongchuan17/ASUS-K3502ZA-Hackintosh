set -eu
cd "$(dirname "$0")/.."
src=候选/source
for t in index test;do
 sed 's/__attribute__((constructor))//g; /static void wait_queue_inflight(/i\
static int checks=0;
 /bool conflict=queue_conflict_locked(q,mask,any,before);/i\
        __atomic_fetch_add(\&checks,1,__ATOMIC_RELAXED);
 ' "$src/queue-candidate.m" >证据/$t.m
 cat 工具/$t.m >>证据/$t.m
 for mode in opt san; do
  flags=-O2
  if [ "$mode" = san ];then flags="-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";fi
  bin=证据/$t-$mode
  clang $flags -I"$src" -DLANE=1 -fblocks -fno-objc-arc -fobjc-weak -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation 证据/$t.m -o "$bin"
  "$bin" >"$bin.log"
 done
done
