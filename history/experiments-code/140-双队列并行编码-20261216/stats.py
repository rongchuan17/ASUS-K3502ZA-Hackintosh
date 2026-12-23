from pathlib import Path
from statistics import median
import sys,json,ast
for name in sys.argv[1:]:
 rows=[list(map(int,r.split())) for r in open(name+'.txt')]
 assert len(rows)==560
 err=Path(name+'.err').read_text()
 assert err.count('installed hooks')==1 and ('v4.34:' if name.startswith(('b','p')) else 'v4.38:') in err
 log=Path(name+'.log').read_text()
 assert name+'-after' in log and 'Traceback' not in log
 print(name,'peak',max(ast.literal_eval(log.split('samples ')[1].splitlines()[0])),'GT1',list(json.load(open(name+'-after.json'))['gt1'].values())[:5])
 for n in [11,32,33,64]:
  times=[]
  for i in range(16):
   group=[r for r in rows if r[0]==i and r[1]==n]
   if not group:continue
   assert [r[2] for r in group]==list(range(n))
   r=group[0]
   times.append([(r[6]-r[4])/1e3,(group[-1][7]-r[6])/1e3,(r[12]-r[4])/1e3])
  assert len(times)==4
  print(n,*[round(median(z),1) for z in zip(*times[1:])], 'total', [round(x[-1]) for x in times])
