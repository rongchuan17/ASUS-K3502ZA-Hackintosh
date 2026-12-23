set -eu
/usr/bin/python3 make.py
bash 工具/build.sh
bash 工具/test.sh
/usr/bin/python3 buildmeter.py
clang++ -std=c++17 -O2 -fobjc-arc -framework Foundation -framework Metal probe.mm -o probe
