set -eu
/usr/bin/python3 -B extract.py
/usr/bin/python3 -B replay.py
for flags in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all"; do
 /usr/bin/clang++ -std=c++17 $flags -I$(echo ../199-*/候选/w2/source) probe.cpp -o probe
 ./probe < ../70-*/events
done
