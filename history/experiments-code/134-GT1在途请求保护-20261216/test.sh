set -eu
/usr/bin/python3 extract.py
for opt in '-O2' '-O1 -fsanitize=address,undefined -fno-sanitize-recover=all'; do
 clang++ -std=c++17 $opt -I候选/gt1/source test.cpp -o test
 for arg in -1 0 1050 1500; do ./test "$arg";done
done
