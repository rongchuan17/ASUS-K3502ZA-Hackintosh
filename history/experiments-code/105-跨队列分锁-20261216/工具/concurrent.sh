set -eu
for i in 0 1; do
 d=证据/test$i
 sed '/^#include <assert.h>$/,$d' "$d/queue-candidate.m" >"$d/concurrent.m"
 cat 工具/concurrent.m >>"$d/concurrent.m"
 for mode in opt san;do
 flags=-O2
 if [ "$mode" = san ];then flags="-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";fi
 clang $flags -fblocks -fno-objc-arc -fobjc-weak -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation "$d/concurrent.m" -o "$d/sync-$mode"
 "$d/sync-$mode"
 done
done
