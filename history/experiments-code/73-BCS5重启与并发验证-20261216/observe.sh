#!/bin/bash
set -eu
../51-*/工具/watch 18 >watch.txt &
pid=$!
trap 'wait "$pid" || true' EXIT
/usr/bin/python3 -B long.py load3
/usr/bin/python3 -B long.py load4
