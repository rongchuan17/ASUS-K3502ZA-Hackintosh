set -eu
for t in base new;do
 clang -O2 -fblocks -fno-objc-arc -Werror -framework Foundation -framework Metal -I证据 "-DINPUT=\"$t.inc\"" 工具/blit.m -o 证据/$t
done
