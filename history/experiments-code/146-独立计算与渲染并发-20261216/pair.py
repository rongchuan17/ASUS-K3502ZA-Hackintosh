import sys,json,statistics as st,collections,re
from pathlib import Path
def parse(n):
 d=json.load(open(n+'-after.json'))
 assert not d['issues'] and not d['rare']['faultCount'] and not d['observations']
 r=[list(map(int,l.split())) for l in open(n+'.txt')]
 err=Path(n+'.err').read_text()
 assert re.findall(r'v9mtlinitfix (v[0-9.]+):.*installed hooks',err)==['v4.39']
 v,g,w,t,x=map(int,re.findall(r'CROSS (.*)',err)[0].split())
 assert len(r)==416 and not t and not x and v==int(n.startswith('x')) and (v or not g)
 logs=[list(map(int,l.split()[1:])) for l in err.splitlines() if l.startswith('wait ')]
 assert len(logs)==416 and sum(z[2] for z in logs)==w
 print(n,'grants',g,'waits',w,'GT1',d['gt1']['changed'])
 out=[]
 for i in range(1,13):
  a=r[i*32:i*32+32]
  assert all(y[0]==i for y in a)
  start=min(y[6] for y in a)
  out.append((a[0][1],sum(y[2] for y in logs[i*32:i*32+32]),(max(y[7] for y in a)-start)/1e6,(a[0][12]-start)/1e6,(a[0][12]-a[0][4])/1e6))
 return out
pairs=collections.defaultdict(list)
for b,x in zip(sys.argv[1::2],sys.argv[2::2]):
 for a,c in zip(parse(b),parse(x)):
  assert a[0]==c[0]
  pairs[a[0]].append((a,c))
for m,z in sorted(pairs.items()):
 print('mode',m,len(z))
 for i in range(1,5):
  dif=[a[i]-b[i] for a,b in z]
  print(i,*[round(st.median([x[k][i] for x in z]),3) for k in (0,1)],round(st.median(dif),3),sum(y>0 for y in dif))
