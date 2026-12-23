f="$1";e="$2";u="$3";c="$4"
for i in {1..470}; do test -s "$e/after-d1.json" && break; sleep 1; done
test -s "$e/after-d1.json" || exit 1
python3 -B "$f/ab2.py" "$u/tests" > "$e/ab2.txt" 2>&1
python3 -B "$f/live.py" > "$e/end.json"
python3 -B "$f/epoch.py" > "$e/epoch.json" 2> "$e/epoch-stderr.txt"
python3 -B "$c/deploy/deploy_v9av.py" verify-post-reboot > "$e/deploy-end.json"
{ date; sysctl kern.bootsessionuuid; pmset -g batt; pmset -g therm; } > "$e/finish.txt"
pmset -g log | awk '$1=="2026-12-13" && $2>="22:47:34" && /Entering Sleep|Entering DarkWake|DarkWake to FullWake|Wake from|WakeTime|Display is turned/ {print substr($0,1,166)} END {print "end of filtered pmset history"}' > "$e/power-end.txt"
python3 -B "$f/events.py" > "$e/events-end.txt"
