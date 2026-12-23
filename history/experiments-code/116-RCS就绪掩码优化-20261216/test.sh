set -eu
src=(../107-*/候选/q3/source)
for mode in opt san;do
 opts=(-O2)
 if [[ $mode = san ]];then opts=(-O1 -fsanitize=address,undefined -fno-sanitize-recover=all);fi
 for t in regression tail check;do
  clang++ -std=c++17 "${opts[@]}" -I. -I"$src" "$t.cpp" -o "$t-$mode"
  ./"$t-$mode"
 done
done
for mode in baseline native;do
 opts=(-O2 -mno-popcnt -mno-sse -mno-sse2)
 if [[ $mode = native ]];then opts=(-O2 -mpopcnt); else opts=(-O2 -mno-popcnt -fno-vectorize -fno-slp-vectorize);fi
 clang++ -std=c++17 "${opts[@]}" bench.cpp -o "bench-$mode"
 ./"bench-$mode" >"$mode.dat"
done
