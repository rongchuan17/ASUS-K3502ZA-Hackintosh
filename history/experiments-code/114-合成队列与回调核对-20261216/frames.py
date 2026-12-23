from pathlib import Path
import json,collections,statistics as st
out=collections.defaultdict(list)
for group in [109,111,113]:
 for p in sorted(next(Path('..').glob(str(group)+'-*')).glob('?C-dual.bin')):
  n=p.name[:2];b=json.loads(p.with_name(n+'-after.json').read_text())
  shown=sorted(set(float(l.split()[5])*1e6 for l in p.with_name(n+'.txt').read_text().splitlines() if float(l.split()[5])>0))
  w=b['trace']['intervals_us']
  left=max(shown[0],min(t for _,t,_,_ in w))+50000
  right=min(shown[-1],b['trace']['snapshot_ns']/1000)-26000
  spans=[(x,y) for x,y,k,s in w if k=='rcs' and not s]
  for a,z in zip(shown,shown[1:]):
   if not left<a<right:continue
   for offset in range(-3,3):
    lo=a+offset*8333;hi=lo+8333
    busy=sum(max(0,min(y,hi)-max(x,lo)) for x,y in spans)
    out[offset,z-a>12500].append((busy,group,n))
for offset in range(-3,3):
 def mean(key):return st.mean(t[0] for t in out[offset,key])
 def run(key,g,n):return [t[0] for t in out[offset,key] if t[1:]==(g,n)]
 rows=[]
 for g,n in sorted(set(t[1:] for t in out[offset,True])):
  if run(False,g,n):rows.append(st.mean(run(True,g,n))-st.mean(run(False,g,n)))
 print(offset,*[(len(out[offset,k]),round(mean(k)),round(st.mean(v[0]>3000 for v in out[offset,k]),3)) for k in (False,True)],'within run median diff',round(st.median(rows)),'positive',sum(v>0 for v in rows),len(rows))
for long in [False,True]:
 rows=[v for v,g,n in out[0,long] if (g,n)!=(111,'3C')]
 print('excluding reversal',long,len(rows),round(st.mean(rows)),round(st.mean(v>3000 for v in rows),3))
