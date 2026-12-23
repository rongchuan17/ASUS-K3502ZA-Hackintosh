from pathlib import Path
import json,collections,statistics as st
ev={};waits={};seen=set()
for p in [Path('natural.json')]+sorted(Path('.').glob('passive*.json')):
 d=json.loads(p.read_text())
 assert d['session']==json.load(open('c-before.json'))['session'] and not d['issues']
 for y,age,cost,k,ok,new in d['phase']['events']:
  if ok and not new and cost<4095:ev[(k,y)]=(age,cost)
 for a,b,k,sat in d['trace']['intervals_us']:
  if not sat:waits[(k,b)]=a
 print(p,d['counters']['csb-sem-fix-bcs'],d['counters']['csb-sem-fix-invalid'],d['counters']['bcs5-count'])
for e,o in [('ccs','rcs'),('bcs','rcs')]:
 records=[]
 for (k,b),a in sorted(waits.items()):
  if k!=e:continue
  near=[(t,age,cost) for (z,t),(age,cost) in ev.items() if z==k and abs(t-b)<=200]
  other=[(t-age,t) for (z,t),(age,cost) in ev.items() if z==o and age<16383 and a<t-age<t<b]
  nested=[(x,y) for (z,y),x in waits.items() if k!=z and z==o and a<x<y<b]
  records.append((b-a,len(near)==1,len(other),len(nested)))
  print(k,b-a,near,len(other),len(nested))
 for threshold in (3000,8333,16666):
  rs=[r for r in records if r[0]>threshold]
  print('summary',e,threshold,len(rs),sum(r[1] for r in rs),sum(r[2]>0 for r in rs),sum(r[3]>0 for r in rs))
