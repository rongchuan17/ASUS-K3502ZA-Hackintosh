set -eu
for mode in opt san; do
 opts=(-O2)
 if [[ $mode = san ]]; then opts=(-O1 -fsanitize=address,undefined -fno-sanitize-recover=all); fi
 for t in late check regression tail trace phase rare;do
  clang++ -std=c++17 "${opts[@]}" -I候选/q5/source "$t.cpp" -o "$t-$mode"
  ./"$t-$mode"
 done
done
