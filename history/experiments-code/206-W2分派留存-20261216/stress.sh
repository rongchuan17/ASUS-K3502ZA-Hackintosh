set -eu
for flags in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";do
 /usr/bin/clang++ -std=c++17 $flags -I候选/b6/source stress.cpp -o stress
 ./stress
done
