set -eu
/usr/bin/python3 -B build.py
clang++ -std=c++17 -O2 -fobjc-arc -fblocks -framework Metal -framework Foundation -framework IOKit order.mm -o order
