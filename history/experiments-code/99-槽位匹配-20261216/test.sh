set -eu
bash replay.sh
python3 -B changed.py
python3 -B flags.py
for f in changed limits flags; do
 clang++ -I候选/slot3/source -std=c++17 -O1 -fsanitize=address,undefined -fno-sanitize-recover=all "$f.cpp" -o "$f"
 ./"$f"
done
python3 -B live.py
for opts in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";do
 for f in live matrix; do
 clang++ -I候选/slot3/source -std=c++17 $opts "$f.cpp" -o "$f"
 ./"$f"
 done
done
