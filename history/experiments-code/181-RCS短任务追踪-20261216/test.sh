set -eu
for flags in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";do
 clang++ -std=c++17 -pthread $flags -I候选/q8/source test.cpp -o test
 ./test
 python3 -B decode8.py
done
