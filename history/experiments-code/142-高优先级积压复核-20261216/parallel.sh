set -eu
for opts in '-O2' '-O1 -fsanitize=address,undefined -fno-sanitize-recover=all'; do
 clang++ -std=c++17 $opts -I候选/q6/source parallel.cpp -o parallel
 ./parallel
done
