import sys,json,collections,statistics as st
from pathlib import Path
exec(Path('fixed.py').read_text().split('exec(s)')[0])
exec(s.replace("yield (r-l","yield x,(r-l"))
def datasets():
 for group,names in [(162,['cd0','cd1']),(163,['c0','c1']),(164,['ct0','ct1'])]:
  for name in names:yield str(next(Path('..').glob(str(group)+'-*'))/name)
def union(rows,l,r):
 total=0
 for a,b in sorted(rows):
  if b<=l or a>=r:continue
  total+=min(b,r)-max(l,a);l=max(l,b)
 return total
g=collections.defaultdict(list)
for n in datasets():
 d=json.load(open(n+'-after.json'));q=d['q6']['rows'];p=d['q7']['push']
 assert not p['excluded'] and not d['q6']['excluded']
 seq=sorted((t,t+c) for _,t,k,c in p['rows'] if c!=None)
 ext={(t,e):a for t,e,a,c in d['rare']['matches']}
 spans=[(t-ext.get((t,e),a),t) for t,a,c,e,ok,chg in d['phase']['events'] if e=='rcs' and ok and not chg and (a<16383 or (t,e) in ext)]
 waits=[(a,b) for a,b,e,sat in d['trace']['intervals_us'] if e=='rcs' and not sat]
 for x,k,v in run(n):
  if v[2]==None or x<seq[0][0]+50000 or x+8333>seq[-1][0]:continue
  y=x+v[2]
  empty=max([t for _,t,lev,bit,why,*_ in q if x<=t<y and why=='empty'] or [x])
  a,b=max((a,b) for a,b in seq if a<=y)
  cb=union(spans,x,y)
  w=union(waits,x,y) if waits and x>waits[0][1] else None
  g[k].append((y-x,empty-x,y-empty,y-a,b-a,a<=y<=b,cb,w,y-x-cb,sum(x<=t<=y for t,_ in seq)))
for k,L in sorted(g.items()):
 print(k,len(L),'median',[st.median([v for v in col if v!=None] or [0]) for col in zip(*L)])
 print('within push',sum(r[5] for r in L),'pre busy>500',sum(r[6]>500 for r in L),'wait',sum(bool(r[7]) for r in L),'wait covered',sum(r[7]!=None for r in L),'nearest<=100',sum(r[3]<=100 for r in L))
