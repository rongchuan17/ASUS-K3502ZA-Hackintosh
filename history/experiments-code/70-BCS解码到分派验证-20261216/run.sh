#!/bin/bash
set -eu
cd "$(dirname "$0")"
python3 extract.py
python3 ../65-*/工具/events.py >events
for flags in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";do
 clang++ -std=c++17 $flags -I$(echo ../65-*/候选/bcs/source) probe.cpp -o probe
 ./probe <events
done
