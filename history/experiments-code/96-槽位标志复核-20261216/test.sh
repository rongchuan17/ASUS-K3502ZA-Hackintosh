set -eu
bash replay.sh
python3 -B changed.py
python3 -B flags.py
for f in changed limits flags; do
 clang++ -I候选/slot2/source -std=c++17 -O1 -fsanitize=address,undefined -fno-sanitize-recover=all "$f.cpp" -o "$f"
 ./"$f"
done
