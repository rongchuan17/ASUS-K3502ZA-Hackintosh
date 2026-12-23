set -eu
for m in opt san; do
 flags=(-O2); if [[ $m = san ]];then flags=(-O1 -fsanitize=address,undefined -fno-sanitize-recover=all);fi
 clang "${flags[@]}" -fobjc-weak -I候选/source -framework Foundation -framework Metal -framework IOSurface 工具/index.m -o 证据/random-$m
 证据/random-$m
done
