import sys,collections,statistics as st,bisect,json
g=collections.defaultdict(list)
for n in sys.argv[1:]:
 r=[list(map(int,l.split())) for l in open(n+'.txt')]
 p=[list(map(float,l.split())) for l in open(n+'.panel')]
 done={round(x[5]*1e6):round(x[10]*1e6) for x in p if x[5]>0}
 v=sorted(done)
 d=json.load(open(n+'-after.json'));w=d['trace']['intervals_us'];q=d['choices']['rows']
 for i in range(1,len(r)//32):
  a=r[32*i:32*(i+1)]
  lo=min(x[6] for x in a)/1e3
  if not v[0]+50000<lo<v[-1]-60000:continue
  for j in [-1,0]:
   b=lo+j*33333;e=b+33333
   gaps=[(x,y) for x,y in zip(v,v[1:]) if b<=x+8333<e and y-x>12500]
   missed=[x+8333*k for x,y in zip(v,v[1:]) for k in range(1,round((y-x)/8333)) if b<=x+8333*k<e]
   g[a[0][1],j].append([len(gaps),len(missed),sum(done[y]<=x for x,y in gaps),sum(b<=x<e for x in v)])
   if j==0 and gaps:
    print(n,i,a[0][1],round(a[0][12]/1e3-lo),[(round(x-lo),y-x,done[y]-x) for x,y in gaps])
for k,z in sorted(g.items()):print(k,len(z),*[sum(t) for t in zip(*z)])
