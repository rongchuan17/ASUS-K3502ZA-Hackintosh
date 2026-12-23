set -eu
for name in "$@";do
 /usr/bin/python3 -B compare.py "$name" >"$name.log" 2>&1
 test "$(grep -c 'installed hooks' "$name.err")" = 1
 case "$name" in
 b*) grep 'v4.34.*installed hooks' "$name.err";;
 x*) grep 'v4.38.*installed hooks' "$name.err";;
 esac
done
