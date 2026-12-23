set -eu
for m in opt san; do
 f=(-O2)
 if [[ $m = san ]]; then f=(-O1 -fsanitize=address,undefined -fno-sanitize-recover=all); fi
 for n in guards reset bcs ws floor refresh test_v9bf; do
 echo "$n $m"
 clang++ -std=c++17 "${f[@]}" -I候选/kernel/source 工具/$n.cpp -o 证据/$n-$m
 证据/$n-$m
 done
 clang "${f[@]}" -fobjc-weak -I候选/source -framework Foundation -framework Metal -framework IOSurface 工具/collision.m -o 证据/collision-$m
 证据/collision-$m
done
