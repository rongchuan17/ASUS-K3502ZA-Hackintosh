set -eu
cmp AsusQ7.hpp 候选/q7/source/AsusQ7.hpp
python3 -B extract.py
for mode in opt san; do
 flags=-O2
 if [ "$mode" = san ];then flags="-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";fi
 clang++ -std=c++17 $flags test.cpp -o "$mode"
 ./"$mode"
 python3 -B check.py
done
