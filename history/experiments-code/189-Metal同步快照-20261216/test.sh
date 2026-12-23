set -eu
mkdir -p 证据
cp 候选/source/v9*.m 证据/
sed 's/__attribute__((constructor))//g' 候选/source/queue-candidate.m > 证据/check.m
cat 工具/test.m >> 证据/check.m
for mode in opt san;do
 flags=-O2
 if [ "$mode" = san ];then flags="-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";fi
 clang $flags -fblocks -fno-objc-arc -fobjc-weak -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation 证据/check.m -o 证据/$mode
 证据/$mode > 证据/$mode.log
 head -1 证据/$mode.log
done
