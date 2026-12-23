import sys,glob; sys.path.insert(0,glob.glob("../142-*")[0]);from guard import main
from pathlib import Path
import contextlib,subprocess as sp,json
times=next(Path('..').glob('120-*/owners'))
for i in range(1,2):
 name='o'+str(i)
 if i:
  with open(name+'.ws','x') as f:sp.run([str(times),'4'],stdout=f,check=True,timeout=12)
 with open(name+'.json','x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q5-slot3-gt1-q6')
 d=json.load(open(name+'.json'))
 print(name,d['time'],d['issues'],d['observations'],flush=True)
 assert not rc and not d['issues'] and d['session']==json.load(open('boot.json'))['session']
