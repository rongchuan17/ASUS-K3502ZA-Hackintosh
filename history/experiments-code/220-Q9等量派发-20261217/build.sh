set -eu
/usr/bin/python3 -B generate.py
/usr/bin/clang++ -std=c++17 -O2 test.cpp -o geom
./geom
/usr/bin/clang++ -std=c++17 -O1 -fsanitize=address,undefined -fno-sanitize-recover=all test.cpp -o checked
./checked
/usr/bin/clang++ -std=c++17 -fobjc-arc -O2 paired.mm -framework Metal -framework Foundation -framework IOKit -o paired
