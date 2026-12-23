from pathlib import Path
import contextlib,json,time
from guard import main
for i in range(4):
 with Path('desk%d.json'%i).open('x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q1')
 d=json.loads(Path('desk%d.json'%i).read_text())
 assert not rc and not d['observations'] and d['session']==json.loads(Path('boot.json').read_text())['session']
 print(i,d['time'],flush=True)
 if i<3:time.sleep(4)
