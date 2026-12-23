set -eu
for i in 0 1;do
 src=候选/source
 if [ $i = 0 ];then src=$(echo ../67-*/候选/source);fi
 sed 's/__attribute__((constructor))//g' "$src/queue-candidate.m" >证据/test$i.m
 cat 工具/probe.m >>证据/test$i.m
 for opts in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";do
 clang $opts -DNEW=$i -I"$src" -fblocks -fno-objc-arc -fobjc-weak -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation 证据/test$i.m -o 证据/test$i
 证据/test$i
 done
done
