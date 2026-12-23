from pathlib import Path
import statistics as st,collections
for ver,names in [(141,['h0','h1']),(145,['f0','f1'])]:
 g=collections.defaultdict(list)
 for n in names:
  root=next(Path('..').glob(str(ver)+'-*'))
  rows=[list(map(int,r.split())) for r in open(root/(n+'.txt'))]
  logs=[list(map(int,r.split()[1:])) for r in open(root/(n+'.err')) if r.startswith('wait ')]
  for i in range(1,13):
   a=sorted(rows[i*32:i*32+32],key=lambda x:x[6])
   for k,x in enumerate(a):
    j,h,w,t,s,d=logs[i*32+k]
    assert (j,h,t,s,d)==(i,k,0,0,0)
    if not w:continue
    start,end=x[6:8]
    assert x[2]>=16
    def counts(at):
     return tuple(sum(y[11]>at and y[2]//16==eng for y in a[:k]) for eng in [0,1])
    def need(c,r):return c>0 and r>=4 and c+r>=10
    stop=next((u for u in sorted(y[11] for y in a[:k] if y[11]>start) if not need(*counts(u))),end)
    if not need(*counts(start)):stop=start
    delta=(end-start)/1e3
    lag=(end-stop)/1e3
    g[x[1]].append((delta,lag,*counts(start)))
    if delta>1000:print(n,i,x[1],k,counts(start),counts(end),round(delta),round(lag))
 for m,z in g.items():
  print('summary',ver,m,len(z),round(sum(x[0] for x in z)),round(sum(max(0,x[1]) for x in z)),round(st.median(x[1] for x in z),1),sum(x[2]+x[3]<10 or x[3]<4 for x in z))
