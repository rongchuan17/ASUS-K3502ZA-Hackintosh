#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p tmp
export TMPDIR="$PWD/tmp/" PYTHONDONTWRITEBYTECODE=1
python3 tools/reports.py > evidence/reports.log
python3 tools/table.py > evidence/tables.md
python3 tools/timeline.py > evidence/timeline.log
python3 tools/compare.py > evidence/compare.log
python3 tools/capture.py --offline ../159-* > evidence/159.json
python3 tools/capture.py --offline ../183-* > evidence/183.json
python3 tests/test_kernel_v26.py > evidence/legacy.log 2>&1
python3 tests/run.py > evidence/new.log 2>&1
python3 tools/verify.py > evidence/verify.log 2>&1
cat evidence/verify.log
