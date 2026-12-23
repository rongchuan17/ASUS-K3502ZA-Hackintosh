set -eu
variant=bcs5-ctx2-q5-slot3-gt1-q6-q7-w1-q8-w2-q9
/usr/bin/python3 -B guard.py $variant >$1-before.json
/usr/bin/time -p /usr/bin/python3 -B watch.py $1 >$1.log 2>&1
/usr/bin/python3 -B guard.py $variant >$1-after.json
tail -5 $1.log
