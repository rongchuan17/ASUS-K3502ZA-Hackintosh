set -eu
for flags in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all"; do
 clang++ -I候选/w1/source -std=c++17 -Wall -Wextra -Werror $flags test.cpp -o "test${flags%% *}"
 "./test${flags%% *}"
done
