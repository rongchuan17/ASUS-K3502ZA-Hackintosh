set -eu
for opt in '-O2' '-O1 -fsanitize=address,undefined -fno-sanitize-recover=all'; do
 for f in late check regression tail; do
  clang++ -std=c++17 $opt -I ../123-*/候选/q4/source "$f.cpp" -o "$f"
  ./"$f"
 done
done
