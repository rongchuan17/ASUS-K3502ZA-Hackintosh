set -eu
for v in base lock size both san; do
 flags='-O2';input=$v
 if [ "$v" = san ];then flags='-O1 -fsanitize=address,undefined -fno-sanitize-recover=all';input=both;fi
 clang $flags -fblocks -fno-objc-arc -Werror -framework Foundation -framework Metal "-DINPUT=\"$input.inc\"" 工具/test.m -o 工具/$v
 echo "$v";工具/$v
done
