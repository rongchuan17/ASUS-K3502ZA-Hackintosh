set -eu
/usr/bin/python3 -B analyze.py a1 b1 b2 a2 | diff - present.json
/usr/bin/python3 -B excluded.py | diff - c1-excluded.json
/usr/bin/python3 -B verify.py
