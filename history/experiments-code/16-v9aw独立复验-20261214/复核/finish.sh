set -u
cd "$(dirname "$0")"/..
e=证据
f=复核
for i in {1..640}; do test -s "$e/finish.txt" && break; sleep 5; done
test -s "$e/finish.txt" || exit 1
python3 -Bu "$f/av1.py" > "$e/av1-check.txt" 2>&1
cat "$e/av1-check.txt"
python3 -Bu "$f/mix2.py" start > "$e/mix2.log" 2>&1
tail -3 "$e/mix2.log"
python3 -Bu "$f/live.py" > "$e/last.json"
python3 -Bu "$f/state.py" last > "$e/last-state.txt" 2>&1
{ date; sysctl kern.bootsessionuuid; pmset -g batt; pmset -g therm; } > "$e/last-state-system.txt"
pmset -g log |awk '$1=="2026-12-14" && $2>="10:37:51" && /Entering Sleep|Entering DarkWake|DarkWake to FullWake|Wake from|WakeTime|Display is turned/ {print substr($0,1,155)} END{print "pmset end"}' > "$e/power-final.txt"
