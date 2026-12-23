from pathlib import Path
import statistics as st,collections,json,struct,bisect
def inputs():
 for group in [109,111,113]:
  for p in sorted(next(Path('..').glob(str(group)+'-*')).glob('?C-dual.bin')):
   n=p.name[:2];b=json.loads(p.with_name(n+'-after.json').read_text())
   frames=[[float(x)*1e6 for x in l.split()] for l in p.with_name(n+'.txt').read_text().splitlines()]
   assert all(x[6]==4e6 and 0<x[3]<=x[4] for x in frames)
   indices=[j for j,x in enumerate(frames) if x[5]>0]
   w=b['trace']['intervals_us']
   assert indices==sorted(indices,key=lambda j:frames[j][5])
   d=list(struct.iter_unpack('<13Q',p.read_bytes()[20:]))
   lo=min(x[0] for x in d)/1e3;hi=max(x[8] for x in d)/1e3
   for i,j in zip(indices,indices[1:]):
    a,z=frames[i][5],frames[j][5]
    if z<=a or a<max(frames[0][0],min(r[1] for r in w))+50000 or a>frames[indices[-1]][5]-26000:continue
    waits=sum(max(0,min(y,a+8333)-max(x,a)) for x,y,k,s in w if k=='rcs' and not s)
    yield (group,n),lo<=a<=hi,z-a,waits,j-i,frames[i],frames[i+1],frames[j]
rows=list(inputs())
for title,rs in [('all',rows),('load',[r for r in rows if r[1]])]:
 for long in [False,True]:
  for busy in [False,True]:
   g=[r for r in rs if (r[2]>12500)==long and (r[3]>3000)==busy]
   if not g:continue
   print(title,long,busy,len(g),'skip',sum(r[4]>1 for r in g))
   for idx in [6,7]:
    print('first' if idx==6 else 'shown',*[round(st.median(r[idx][k]-r[5][5] for r in g)) for k in [0,1,7,2,8,3,4,10]],'ended by start,4ms,8ms',*[sum(r[idx][4]<=r[5][5]+v for r in g) for v in [0,4000,8333]])
