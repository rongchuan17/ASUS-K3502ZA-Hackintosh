#!/bin/bash
set -euo pipefail
export TMPDIR="$PWD/tmp/" PYTHONDONTWRITEBYTECODE=1
mkdir -p tests
src=(../231-*/source)
cmp "${src[0]}"/ASUSStrandedChannelDiag.hpp ../229-*/stage2-kernel/source/ASUSStrandedChannelDiag.hpp
sed -e 's/SRC = V26 \/ "source"/SRC = next(WS.glob("231-*\/source"))/' ../231-*/tests/test_kernel_v26.py > tests/test_kernel_v26.py
python3 -B tests/test_kernel_v26.py > evidence/legacy.log
cmp tests/kernel_v26_tests.log ../229-*/tests/kernel_v26_tests.log
tail -1 evidence/legacy.log
nm -uj ../231-*/candidate-build/*.kext/Contents/MacOS/NootedGreen | LC_ALL=C sort > tmp/ccs2-imports
nm -uj ../229-*/stage2-kernel/candidate-build/*.kext/Contents/MacOS/NootedGreen | LC_ALL=C sort > tmp/v26-imports
cmp tmp/ccs2-imports tmp/v26-imports
wc -l tmp/ccs2-imports
