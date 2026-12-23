set -eu
for m in opt san; do
 flags=(-O2); if [[ $m = san ]];then flags=(-O1 -fsanitize=address,undefined -fno-sanitize-recover=all);fi
 for n in fair fair_regression;do
 clang++ -std=c++17 "${flags[@]}" -I候选/fair/source 工具/$n.cpp -o 证据/$n-$m
 证据/$n-$m
 done
done
