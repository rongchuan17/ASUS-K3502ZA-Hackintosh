from pathlib import Path
import subprocess as sp,sys
f=Path(__file__).resolve().parent;e=f.parent/'证据';z=Path(sys.argv[1])
with (e/'stats.jsonl').open('w') as a,(e/'load.csv').open('w') as b:
 p=sp.Popen([sys.executable,'-B',f/'observe.py','48','0.5'],stdout=a)
 q=sp.run([z/'gpuload'],stdout=b,timeout=35)
 print('compute',q.returncode,'observe',p.wait(timeout=35))
