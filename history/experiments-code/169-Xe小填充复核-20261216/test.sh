set -eu
for v in base new san; do
 flags=
 input=$v
 if [ "$v" != base ];then flags=-DCANDIDATE;fi
 if [ "$v" = san ];then flags="$flags -fsanitize=address,undefined -fno-sanitize-recover=all";input=new;fi
 clang -O2 -fblocks -fno-objc-arc -Werror -framework Foundation -framework Metal -I证据 "-DINPUT=\"$input.inc\"" $flags 工具/test.m -o 证据/$v
done
证据/new
证据/san
