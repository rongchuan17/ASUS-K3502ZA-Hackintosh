f="$1"; e="$2"; z="$3"; t="$4"
for i in {1..485};do test -s "$e/after-pair.json" && break;sleep 1;done
test -s "$e/after-pair.json" || exit 1
for k in 1 2 3; do "$t/test_v411_resources_extended" > "$e/repeat-$k.txt" 2>&1; echo "run $k $?" >> "$e/repeat-log.txt"; done
REPEATS=5 "$z/res" > "$e/res.txt" 2>&1;echo "five $?" >> "$e/repeat-log.txt"
python3 -B "$f/live.py" > "$e/after-res.json"
python3 -B "$f/d1.py" "$z" > "$e/d1-log.txt" 2>&1
python3 -B "$f/live.py" > "$e/after-d1.json"
pmset -g therm > "$e/therm.txt"
