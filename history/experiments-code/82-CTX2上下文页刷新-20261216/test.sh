set -eu
/usr/bin/python3 -B verify.py
for opts in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";do
 clang++ -std=c++17 $opts test.cpp -o check-page
 ./check-page
done
