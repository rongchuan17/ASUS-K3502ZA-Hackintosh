from pathlib import Path
import json,statistics as st
for p in [Path("p0-end.json"),Path("p1-end.json")]+sorted(Path('..').glob('122-*/[efgh]?-after.json')):
 n=str(p).rsplit('-',1)[0]
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 lo,hi=rows[0][1]/1000,rows[-1][7]/1000
 d=json.load(open(p));events=d['phase']['events']
 assert not d['issues'] and events[0][0]<lo-5000 and d['trace']['intervals_us'][0][1]<lo
 pairs=[];count=0
 for a,b,k,s in d['trace']['intervals_us']:
  if not lo<a<hi or k!='rcs' or s:continue
  count+=1
  candidates=[(t-u-a,b-t,c,b-t-c,b-a) for t,u,c,e,ok,new in events if e==k and ok and not new and u<16383 and c<4095 and a<t<=b and abs(t-u-a)<500]
  if len(candidates)==1:pairs.extend(candidates)
 print(p.stem,count,len(pairs),[(min(v),st.median(v),max(v)) for v in zip(*pairs)])
