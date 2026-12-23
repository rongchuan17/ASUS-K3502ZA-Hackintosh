import json,statistics as st,collections
from pathlib import Path
def jobs(path):
 d=json.loads(path.read_text())
 assert not d['issues'] and not d['rare']['faultCount']
 q=d['q8']
 assert all(a[0]+1==b[0] for a,b in zip(q,q[1:]))
 picks=d['choices']['rows']
 long={t:dur for t,dur,_,eng,ok,ch in d['phase']['events'] if eng=='rcs' and ok and not ch and 2000<=dur<16383}
 def pick(t):
  a=[r for r in picks if abs(r[1]-t)<=70]
  if len(a)==1 and a[0][2:4]==[0,1]:return a[0]
 for (_,t,_,_,ch),(_,v,age,_,changed) in zip(q,q[1:]):
  if ch or t not in long:continue
  start=t-long[t]
  a=pick(start)
  if not a:continue
  b=pick(v-age) if age and not changed and 0<=v-age-t<=100 else None
  pair=b and b[0]==a[0]+1
  yield start,v,long[t],age if pair else None
def show(label,rows):
 pairs=[r[3] for r in rows if r[3]!=None]
 print(label,len(rows),len(pairs),st.median(pairs) if pairs else '-',sum(700<=x<=1500 for x in pairs))
if __name__=='__main__':
 groups=collections.defaultdict(list)
 for p in sorted(next(Path('..').glob('188-*')).glob('*.panel')):
  r=[list(map(float,l.split())) for l in p.read_text().splitlines()]
  j=list(jobs(p.with_name(p.stem+'-after.json')))
  # Only count jobs contained within stable portions. Exclude in-flight copies.
  for key,x,y in [('warm',r[2][2],r[24][1]),('load',r[26][2],r[119][2]),('tail',max(r[119][5],r[119][10]),r[-1][2])]:
   rows=[row for row in j if x*1e6<row[0]<row[1]<y*1e6]
   show(p.stem+key,rows)
   groups[key]+=rows
 for k,g in groups.items():show(k,g)
