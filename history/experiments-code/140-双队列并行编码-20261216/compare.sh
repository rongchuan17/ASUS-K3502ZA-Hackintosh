set -eu
for name in "$@";do
 /usr/bin/python3 -B run.py "$name" >"$name.log" 2>&1
 test "$(grep -c 'installed hooks' "$name.err")" = 1
 case "$name" in
 *) grep 'v4.34.*installed hooks' "$name.err";;

 esac
done
