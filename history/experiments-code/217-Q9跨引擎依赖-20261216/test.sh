set -eu
for v in opt san;do
 f="-O2"
 if [ "$v" = san ];then f="-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";fi
 /usr/bin/clang++ -std=c++17 -Werror -Wall -pthread $f -I候选/q9/source test.cpp -o "test-$v"
 ./"test-$v"
done
