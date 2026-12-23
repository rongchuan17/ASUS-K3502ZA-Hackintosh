from collections import Counter,defaultdict
from statistics import median
import json,sys
D={};E={};Q={};g=defaultdict(list)
for name in sys.argv[1:]:
 d=json.load(open(name))
 assert not d['issues'] and not d['rare']['faultCount']
 for r in d['q7']['display']['rows']:
  assert D.setdefault(r[0],r)==r
 for r in d['q6']['rows']:Q[r[0]]=r
 ext={(t,e):a for t,e,a,c in d['rare']['matches']}
 for t,a,c,e,ok,changed in d['phase']['events']:
  if ok and not changed and a>=2000 and (a<16383 or (t,e) in ext):E[t,e]=ext.get((t,e),a),c
print(len(D),len(E),Counter(e for t,e in E),Counter(r[4] for r in Q.values()))
for e in ('rcs','ccs','bcs'):
 r=[(a,c) for (t,k),(a,c) in E.items() if k==e]
 if r:print(e,'median max >8333 callbackMax',median(a for a,c in r),max(a for a,c in r),sum(a>8333 for a,c in r),max(c for a,c in r))
rows=sorted(D.values()); marks=[(i,t) for i,t,k,c in rows if k==6]
for (i,a),(j,b) in zip(marks,marks[1:]):
 if b<=a or any(x not in D for x in range(i,j+1)):continue
 subs=[D[k][1] for k in range(i+1,j) if D[k][2]==2]
 kind='fast' if b-a<=12500 else 'double' if b-a<=21000 else 'long'
 g[kind].append([b-a,any(a<=t<a+8333 for t in subs),bool(subs),*[max([0]+[min(b,t)-max(a,t-v) for (t,k),(v,c) in E.items() if k==e and a<t<b+80000]) for e in ('rcs','ccs','bcs')]])
for k,r in g.items():
 print(k,len(r),median(x[0] for x in r),sum(x[1] for x in r),sum(x[2] for x in r),*[sum(x[j]>=6000 for x in r) for j in (3,4,5)])
