set -e
f="$1"
e="$2"
z="$3"
u="$4"
for i in {1..420};do test -s "$e/after-multi.json" && break;sleep 1;done
test -s "$e/after-multi.json"
python3 -B "$f/ab.py" "$u/tests" > "$e/ab.txt" 2>&1
python3 -B "$f/live.py" > "$e/after-ab.json"
python3 -B "$f/paired.py" "$z" > "$e/paired.txt" 2>&1
python3 -B "$f/video.py" "$z" test > "$e/video.txt"
python3 -B "$f/planes.py" "$z" test > "$e/planes.txt"
python3 -B "$f/live.py" > "$e/after-pair.json"
