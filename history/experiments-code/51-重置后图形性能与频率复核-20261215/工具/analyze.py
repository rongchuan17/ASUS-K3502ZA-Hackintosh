import csv,statistics as st,collections,math
from pathlib import Path
for fname in ['session','control','control2']:
 p=Path('证据')
 a=[z.split() for z in (p/(fname+'.txt')).read_text().splitlines()]
 get=lambda k:[list(map(int,r[1:])) for r in a if r[0]==k]
 start=int(next(r[2] for r in a if r[0]=='START' and r[5]=='link=0'))
 assert a[-1][0]=='END' and 'WindowServer' in a[0]
 v=get('V');s=get('S');e=get('E');links=[r for r in get('L') if r[3]>=start]
 q=[r for r in get('Q') if r[1]==0 and r[2]>=start]
 print(fname,'ticks',len(v),'max interval ms',round(max(b[0]-a[0] for a,b in zip(v,v[1:]))/1e6,3),'delta S', [y-x for x,y in zip(s[0],s[-1])])
 print('CPU records by channel/kind/peer',collections.Counter((r[0],r[2],r[7]) for r in links),'max CPU us',max([(r[4]-r[3])/1000 for r in links] or [0]),'missed seq',sum(b[1]-a[1]-1 for a,b in zip(links,links[1:]) if a[0]==b[0]))
 out=[]
 for t,g in __import__('itertools').groupby(q,key=lambda r:r[2]):
  g=list(g);u=g[-1][0];ms=(g[-1][-1]-g[0][-1])/1e6
  if len(g)!=2 or (g[0][0]-t)>5e6 or abs((u-t)/1e6-ms)>5:continue
  z=[r for r in s if t<=r[0]<=u]
  w=[((b[5]-a[5])&0xffffffff)/2**a[2]*1e9/(b[0]-a[0]) for a,b in zip(e,e[1:]) if a[0]>=t and b[0]<=u]
  waits=[r[7] for r in links if t<=r[3]<=u and r[2]==1]
  out.append(dict(sec=round((t-start)*1e-9,5),ms=round(ms,4),floor=[r[1] for r in z],busy=[r[2] for r in z],watts=[round(y,2) for y in w],rcs=z[-1][3]-z[0][3] if len(z)>1 else '',peers=waits))
 with open(p/(fname+'.csv'),'w') as f:
  if out:
   c=csv.DictWriter(f,fieldnames=out[0]);c.writeheader();c.writerows(out)
 x=sorted(r['ms'] for r in out)
 print('all q GPU delta >50',sum(b[3]-a[3]>=5e7 for a,b in zip(q,q[1:])), 'max', max(b[3]-a[3] for a,b in zip(q,q[1:]))/1e6)
 if x: print('matched n/median/p95/max/>=50/>=200',len(x),st.median(x),x[math.ceil(.95*len(x))-1],max(x),sum(y>=50 for y in x),sum(y>=200 for y in x))
 for r in out:
  if r['ms']>=200:print(*r.values())
