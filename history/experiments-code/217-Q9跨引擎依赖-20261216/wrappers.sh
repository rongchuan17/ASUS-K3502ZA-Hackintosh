set -eu
/usr/bin/python3 -B extract.py
for flags in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";do
 /usr/bin/clang++ -std=c++17 -Werror -Wall $flags -I候选/q9/source wrappers.cpp -o wrappers
 ./wrappers
done
