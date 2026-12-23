set -eu
for t in base zero;do
 flags=(-fblocks -fno-objc-arc -Werror -framework Foundation -framework Metal -I证据 "-DINPUT=\"$t.inc\"")
 if [[ "$t" == zero ]];then flags+=(-DNEW=1);fi
 clang "${flags[@]}" -O2 工具/mock.m -o 证据/$t
 clang "${flags[@]}" -O1 -fsanitize=address,undefined -fno-sanitize-recover=all 工具/mock.m -o 证据/$t-san
 证据/$t-san 1000 >证据/$t-san.log
done
for i in base zero zero base zero base base zero;do 证据/$i 50000;done
