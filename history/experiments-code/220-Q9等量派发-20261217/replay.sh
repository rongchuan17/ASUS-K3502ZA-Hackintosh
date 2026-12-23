set -eu
/usr/bin/python3 -B extract.py
/usr/bin/python3 -B replay.py
for flags in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all"; do
 /usr/bin/clang++ -std=c++17 $flags -I$(echo ../217-*/候选/q9/source) probe.cpp -o probe
 set -- ../70-*/events
 test "$#" = 1
 ./probe < "$1"
done
