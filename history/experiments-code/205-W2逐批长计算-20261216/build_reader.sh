set -eu
/usr/bin/clang -O3 -Wall -Werror -dynamiclib detect.c -o detect.dylib
/usr/bin/python3 -B - <<'PY'
from pathlib import Path
s=Path('fast.py').read_text().replace('def scan(b):','''import ctypes as ct
detect=ct.CDLL(str(Path('detect.dylib').resolve())).suspect
detect.argtypes=[ct.c_char_p,ct.c_size_t]
detect.restype=ct.c_int
def scan(b):''').replace(' hits={}', ' hits={}\n if detect(bytes(b),len(b))==0:return n,f,hits')
Path('light.py').write_text(s)
PY
sed 's/from retain import/from light import/' test.py > light_test.py
/usr/bin/python3 -B light_test.py
