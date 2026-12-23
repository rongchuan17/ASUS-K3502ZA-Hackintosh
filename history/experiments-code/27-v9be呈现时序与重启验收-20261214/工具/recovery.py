"""Count 3+1 and 1+3 display cycles on a stable requested grid, preserving overlap."""
from lib import *
def measure(file,arm):
 a=[r for r in rows(file) if r['shown']>0 and r['submitted']]
 u=1/120
 def near(v,n):return abs(v-n*u)<=.0022
 def ready(x):return x['requested']-(x['completed'] or x['commit'])>=u
 def good(x,y):return near(y['requested']-x['requested'],2)
 def slot(x,y):
  dt=y['shown']-x['shown']
  return next((t for t in [1,2,3] if near(dt,t)),0)
 pairs=list(zip(a,a[1:]))
 bad=[(x,y) for x,y in pairs if slot(x,y)!=2]
 early=[(x,y) for x,y in pairs if good(x,y) and ready(x) and ready(y)]
 flips=[(x,y,z) for x,y,z in zip(a,a[1:],a[2:]) if good(x,y) and good(y,z) and near(z['shown']-x['shown'],4) and (slot(x,y),slot(y,z)) in [(3,1),(1,3)]]
 indices=set()
 for x,y,z in flips:
  indices.update([y['seq'],z['seq']])
 check(len(indices)<=len(bad),'coverage')
 return dict(case=arm,run=file.parent.name,pairs=len(pairs),bad=len(bad),early=len(early),early_bad=sum(slot(x,y)!=2 for x,y in early),flip31=sum(slot(x,y)==3 for x,y,z in flips),flip13=sum(slot(x,y)==1 for x,y,z in flips),unique_bad_in_flips=len(indices),all_three_early=sum(all(ready(k) for k in triple) for triple in flips))
records=[]
for key,glob,label in [('traces','heavy*','draw'),('routes','*D','direct'),('routes','*R','render')]:
 part=[measure(p,label) for p in sorted((j/key).glob(glob+'/frames.csv.ticks'))]
 print(label,{k:sum(r[k] for r in part) for k in list(part[0])[2:]})
 records.extend(part)
table(j/'recovery.csv',records)
