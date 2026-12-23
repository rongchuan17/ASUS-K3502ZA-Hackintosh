set -eu
for t in base zero; do
 clang -fblocks -O2 -fno-objc-arc -Werror -framework Foundation -framework Metal -I证据 "-DINPUT=\"$t.inc\"" "-DFILL=\"$t.fill\"" 工具/blit.m -o 证据/$t-blit
done
