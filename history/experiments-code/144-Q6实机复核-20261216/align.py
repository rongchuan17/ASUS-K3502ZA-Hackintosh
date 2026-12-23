from pathlib import Path
import sys,statistics as st,json,collections,bisect
g=collections.defaultdict(list)
for n in sys.argv[1:]:
 r=[list(map(int,l.split())) for l in open(n+'.txt')]
 p=[list(map(float,l.split())) for l in open(n+'.panel')]
 done={round(x[5]*1e6):round(x[10]*1e6) for x in p if x[5]>0}
 v=sorted(done)
 d=json.load(open(n+'-after.json'));w=d['trace']['intervals_us'];q=d['choices']['rows']
 T=[x[1] for x in q]
 assert T==sorted(T)
 for i in range(1,len(r)//32):
  a=r[32*i:32*(i+1)]
  lo=min(x[6] for x in a)/1e3
  if not max(v[0],T[0],w[0][1])+40000<lo<min(v[-1],T[-1])-55000:continue
  for j in [-1,0]:
   b=lo+j*33333;e=b+33333
   gaps=[(x,y) for x,y in zip(v,v[1:]) if b<=x<e and y-x>12500]
   ws=[(x,y,h) for x,y,h,s in w if x<e and y>b and not s]
   tiers=collections.Counter(x[2] for x in q if b<=x[1]<e)
   count=sum(b<=x<e for x in v)
   g[a[0][1],j].append([count,len(gaps),sum(done[y]<=x for x,y in gaps),tiers[0],tiers[2],*[sum(h==eng for x,y,h in ws) for eng in ['rcs','ccs','bcs']]])
for k,z in sorted(g.items()):
 print(k,len(z),*[sum(t) for t in zip(*z)])
