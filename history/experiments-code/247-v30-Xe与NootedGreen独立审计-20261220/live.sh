#!/bin/zsh
set -eu
date
/usr/sbin/ioreg -r -c IntelAccelerator -l -w0 | grep -E '"xe-rec-(l3mocs-|ex-on|on")|PerformanceStatistics"|xe-rec-(count|wa-)|"xe-.*801' | grep -Eo '"(recoveryCount|gartUsedBytes|inUseSysMemoryBytes|orphanedReusableSysMemory(Bytes|Count)|xe-rec-[^"]+)" *= *[0-9]+'
/usr/sbin/ioreg -l -w0 -p IOService | grep -E '"asus-(gva-pci-read32-fix|orphan-cap-state|ui-timeout-build|bcs-wake-source-build)"' |cut -c1-180
/usr/bin/python3 - <<'PY'
from pathlib import Path
import json
b=json.loads(next(Path().glob("01-*/运行态采集/v30-*.json")).read_text())
print('gpuRestart files with mtime >= archived boot',sum(p.stat().st_mtime>=b['boot_time_epoch'] for p in Path('/Library/Logs/DiagnosticReports').glob('*.gpuRestart')))
PY
