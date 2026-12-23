#!/bin/bash
set -euo pipefail
export TMPDIR="$PWD/tmp/" PYTHONDONTWRITEBYTECODE=1
/usr/bin/python3 -B tests/test_kernel_v26.py > evidence/legacy.log
/usr/bin/python3 -B tests/run.py > evidence/new.log
/usr/bin/python3 -B tests/order.py > evidence/order.log
for mode in O2 ASAN_UBSAN; do
  flags=(-O2)
  if [[ "$mode" = ASAN_UBSAN ]]; then flags=(-O1 -fsanitize=address,undefined -fno-sanitize-recover=all); fi
  /usr/bin/clang++ -std=c++17 -Wall -Wextra -Werror -Isource "${flags[@]}" tests/boundary.cpp -o "tmp/boundary-$mode"
  "tmp/boundary-$mode" > "evidence/boundary-$mode.log"
done
/usr/bin/python3 -B tests/forced.py > evidence/forced.log
bash tools/origin.sh
/usr/bin/python3 -B tests/decode.py > evidence/decode.log
