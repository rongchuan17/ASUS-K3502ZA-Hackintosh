set -eu
for mode in opt san;do
 flags=-O2
 if [[ $mode = san ]];then flags="-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";fi
 clang $flags -fblocks -fno-objc-arc -Werror -framework Foundation -framework Metal -I证据 '-DINPUT="new.inc"' 工具/route.m -o 证据/route-$mode
 证据/route-$mode
done
