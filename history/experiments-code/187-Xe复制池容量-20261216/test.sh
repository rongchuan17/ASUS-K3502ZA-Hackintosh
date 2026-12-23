set -eu
for flag in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";do
 clang $flag -fblocks -fno-objc-arc -Werror -framework Foundation -framework Metal '-DINPUT="size.inc"' 工具/test.m -o 工具/test
 工具/test
done
