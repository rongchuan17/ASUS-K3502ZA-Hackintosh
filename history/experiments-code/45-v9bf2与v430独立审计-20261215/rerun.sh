set -eu
cd "$(dirname "$0")"
base=$(echo ../44-*)
tmp=$(mktemp -d)
clang++ -std=c++17 -O2 "$base/工具/test_v9bf.cpp" -o "$tmp/test"
"$tmp/test"
clang++ -std=c++17 -O1 -fsanitize=address,undefined -fno-sanitize-recover=all "$base/工具/test_v9bf.cpp" -o "$tmp/check"
"$tmp/check"
/usr/bin/python3 -B - <<'PY'
from pathlib import Path
import runpy
tool = next(Path('..').glob('44-*/工具/test_v430_correctness.py'))
driver=runpy.run_path(str(tool))
driver['main'].__globals__['EVIDENCE']=Path('metal-results').resolve()
driver['main']()
PY
