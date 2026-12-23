set -eu
for k in base new;do
 src=候选/source
 if [ "$k" = base ];then src=$(echo ../67-*/候选/source);fi
 sed 's/__attribute__((constructor))//g' "$src/queue-candidate.m" >证据/$k.m
 cat 工具/bench.m >>证据/$k.m
 clang -O2 -I"$src" -fblocks -fno-objc-arc -fobjc-weak -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation 证据/$k.m -o 证据/$k
done
for i in {1..5};do for k in base new new base; do 证据/$k >>证据/$k.log; done; done
