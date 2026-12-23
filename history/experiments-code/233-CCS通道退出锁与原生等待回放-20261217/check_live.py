from pathlib import Path
import sys
sys.path.insert(0,str(next(Path('..').glob('231-*/acceptance')).resolve()))
from capture import Reader,now,decode,KEYS
print(now())
for acc in (False,True):
    reader=Reader(acc)
    try:
        if not acc:
            for name in KEYS:
                decoded=decode(name,reader.read(name))
                print(name,'cursor',decoded['next'],'digest',decoded['sha256'])
        else:
            for name in ['rec-resets','wake-timeout-count','ccs-duplicate-null','ccs-resume-notifies','ccs2-order','perf-rb-submits-ccs']:
                print(name,reader.read(name))
    finally:reader.close()
print('Dec 17 gpuRestart report times')
for f in sorted(Path('/Library/Logs/DiagnosticReports').glob('Kernel_2026-12-17-*.gpuRestart')):print(f.name.split('_')[1])
print(now())
