set -eu
/usr/bin/python3 -B replay.py
for opts in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";do
 clang++ -I候选/slot3/source -std=c++17 $opts replay.cpp -o check-replay
 ./check-replay
done
