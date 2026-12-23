#!/bin/bash
set -euo pipefail
export TMPDIR="$PWD/tmp/" PYTHONDONTWRITEBYTECODE=1
src=(source)
python3 -B tests/native.py > evidence/native.log
clang -c tmp/local.s -o tmp/local.o
nm -uj tmp/local.o | sort > evidence/effects.txt
printf '%s\n' _begin _control _emit _enableIRQ _initAddress _marker _noteRef _observeSubmit _reserve _sameContext _space _storage _zeroRing | sort | cmp - evidence/effects.txt
for mode in O2 ASAN_UBSAN; do
  flags=(-O2)
  if [[ "$mode" = ASAN_UBSAN ]]; then flags=(-O1 -fsanitize=address,undefined -fno-sanitize-recover=all); fi
  clang++ -std=c++17 -Wall -Wextra -Werror -I"${src[0]}" "${flags[@]}" tests/origin.cpp tmp/local.o -o "tmp/check-$mode"
  "tmp/check-$mode" > "evidence/$mode.log"
done
cmp evidence/O2.log evidence/ASAN_UBSAN.log
cat evidence/O2.log
