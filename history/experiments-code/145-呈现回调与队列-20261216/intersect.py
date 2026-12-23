import json,collections,statistics as st
from pathlib import Path
for ver,names in [(141,['h0','h1']),(145,['f0','f1'])]:
 g=collections.defaultdict(list)
 for n in names:
  root=next(Path('..').glob(str(ver)+'-*'))
  rows=[list(map(int,l.split())) for l in open(root/(n+'.txt'))]
  d=json.load(open(root/(n+'-after.json')))
  q=d['choices']['rows']; w=d['trace']['intervals_us']
  for i in range(1,13):
   batch=rows[32*i:32*i+32]
   start=min(x[6] for x in batch)/1000
   if not max(q[0][1],w[0][1])+5000<start<q[-1][1]-20000:continue
   end=batch[0][12]/1000
   first=min(x[8] for x in batch)/1000
   matches=[]
   for a,b,h,sat in w:
    if h!='rcs' or sat or not a<start+500 or b<=start:continue
    m=[x for x in q if 0<=a-x[1]<150]
    if len(m)==1 and m[0][2:4]==[0,1] and not any(a<r[1]<b-5 for r in q):matches.append((a,b))
   g[bool(matches)].append((first-start,end-start))
   if matches: print(ver,n,i,round(start),round(matches[0][1]-start),round(first-start),round(end-start))
 for k,v in g.items():print('group',ver,k,len(v),*[round(st.median(t)) for t in zip(*v)])
