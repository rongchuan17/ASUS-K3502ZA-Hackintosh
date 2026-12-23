from pathlib import Path
import collections,json,statistics as st,sys
for n in sys.argv[1:]:
 d=json.load(open(n+'.json'))
 q=collections.defaultdict(list)
 for l in Path(n+'.ws').read_text().splitlines():
  if l.startswith('R '):
   _,a,b,k,t,g=l.split()
   q[k].append((int(a)/1e3,int(b)/1e3,int(t)/1e3,int(g)/1e3))
 p=d['phase']['events']
 lo=max(p[0][0],max(v[0][0] for v in q.values()))+10000
 hi=min(v[-1][1] for v in q.values())-10000
 for k,v in q.items():
  stamps=set(z[2] for z in v if lo<z[2]<hi)
  print(n,k,len(stamps),'gpu ms',round((v[-1][3]-v[0][3])/1e3))
  for eng in ('rcs','ccs','bcs'):
   rows=[t-age for t,age,c,e,ok,new in p if ok and not new and e==eng and age<16383 and lo<t-age<hi]
   print(eng,len(rows),*[sum(any(abs(u+s-w)<=250 for w in stamps) for u in rows) for s in (-4000,0,4000)])
 for eng in ('rcs','ccs','bcs'):
  rows=[t for t,age,c,e,ok,new in p if ok and not new and e==eng and age>8333 and lo<t<hi]
  other=[t for t,age,c,e,ok,new in p if ok and not new and e==('ccs' if eng=='rcs' else 'rcs')]
  print('cofinish',eng,len(rows),*[sum(any(abs(u+s-w)<=200 for w in other) for u in rows) for s in (-4000,0,4000)])
