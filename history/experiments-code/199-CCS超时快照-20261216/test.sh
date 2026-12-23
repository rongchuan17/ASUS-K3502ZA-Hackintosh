set -eu
for flags in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all"; do
 clang++ -std=c++17 $flags -I候选/w2/source test.cpp -o test
 ./test
done
