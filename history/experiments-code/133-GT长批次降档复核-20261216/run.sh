set -eu
for flags in '-O2' '-O1 -fsanitize=address,undefined -fno-sanitize-recover=all'; do
 for t in test legacy;do
 clang++ -std=c++17 $flags $t.cpp -o $t
 ./$t
 done
done
