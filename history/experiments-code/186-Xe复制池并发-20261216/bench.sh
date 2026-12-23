set -eu
for v in base lock;do
 clang -O2 -fblocks -fno-objc-arc -Werror -framework Foundation -framework Metal "-DINPUT=\"$v.inc\"" 工具/bench.m -o 工具/bench-$v
done
for v in base lock lock base;do
 工具/bench-$v |sed "s/^/$v /"
done
