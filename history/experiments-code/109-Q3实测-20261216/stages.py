from pathlib import Path
import struct,statistics as st,collections,re,json
acc=collections.defaultdict(list)
for group in [89,91,95,101,104,106,109]:
 root=next(Path('..').glob(str(group)+'-*'))
 for p in sorted(root.glob('?C-dual.bin')):
  n=p.name[:2]
  raw=p.read_bytes()
  assert len(raw)==20+1600*104
  data=list(struct.iter_unpack('<13Q',raw[20:]))
  log=p.with_suffix('.log').read_text()
  marks={int(k):int(t) for k,t in re.findall(r'STAGE (\d+) (\d+)',log)}
  assert 'errors=0 wrong=0' in log
  cmd=[list(map(int,l.split()[1:])) for l in log.splitlines() if l.startswith('CMD ')]
  assert len(cmd)==16
  firstRender=min(z[3] for z in cmd if not z[2]);firstCompute=min(z[3] for z in cmd if z[2])
  lo=marks[401];hi=max(x[8] for x in data)
  rows=[list(map(float,l.split())) for l in (root/(n+'.txt')).read_text().splitlines()]
  assert all(z[6]==4 for z in rows)
  shown=list(dict.fromkeys(z[5]*1e9 for z in rows if z[5]>0))
  bins=[('init',marks[38],marks[40]),('firstR',firstRender,firstRender+75e6),('firstC',firstCompute,firstCompute+75e6),('before',lo-180e6,lo),('steady',lo,hi),('after',hi+50e6,hi+230e6)]
  out=[]
  for k,a,b in bins:
   # Frame period by start, including intervals that cross the right edge.
   gaps=[(y-x)/1e6 for x,y in zip(shown,shown[1:]) if a<=x<b]
   if not gaps:continue
   acc[k].append(gaps)
   out.append((k,sum(x>12.5 for x in gaps),len(gaps),round(max(gaps),2)))
  print(group,n,*out)
for k,t in acc.items():
 v=sum(t,[])
 print(k,len(t),sum(g>12.5 for g in v),len(v),round(100*sum(g>12.5 for g in v)/len(v),2),round(max(v),2),round(st.mean([sum(g>12.5 for g in x)/len(x) for x in t])*100,2))
