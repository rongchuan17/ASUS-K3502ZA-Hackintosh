import statistics as st,sys,json,collections,math
def q(l,p=.95):return round(sorted(l)[math.ceil(p*len(l))-1],3)
agg=collections.defaultdict(list)
for n in sys.argv[1:]:
 start,order=open(n+'.plan').read().split();start=int(start)
 for side in ('before','after'):
  d=json.load(open(n+'-'+side+'.json'))
  assert not d['issues'] and not d['rare']['faultCount']
 frames=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert all(r[6]==4 for r in frames)
 times=sorted(set(r[5]*1e9 for r in frames if r[5]>0))
 gaps=[(a+8333333,(b-a)/1e6) for a,b in zip(times,times[1:])]
 assert times[0]<start and times[-1]>start+3360000000 and 8<st.median(g for _,g in gaps)<8.7
 workers={}
 for v in 'bx':
  ls=open(n+v+'.txt').read().splitlines()
  assert ls[0]=='ready' and len(ls)==15
  workers[v]=[list(map(int,l.split())) for l in ls[1:]]
  for j,r in enumerate(workers[v]):
   assert r[:3]==[j,32,4096] and r[6]==(64 if v=='b' else 6) and r[9]-r[7]==r[4]
 for i,v in enumerate(order):
  t=start+560000000*i;end=t+490000000
  work=[] if v=='i' else [r for r in workers[v] if t<=r[7]<end]
  assert len(work)==(0 if v=='i' else 7)
  slip=[(r[7]-t-j*70000000)/1e6 for j,r in enumerate(work)]
  assert not work or max(r[9] for r in work)<t+560000000
  g=[dt for a,dt in gaps if t<=a<end]
  lat=[(r[5]-r[0])*1000 for r in frames if t<=r[0]*1e9<end and r[5]>0]
  count=sum(t<=a<end for a in times)
  late=sum(dt>12.5 for dt in g)
  print(n,i,v,count,late,q(lat),round(max(slip or [0]),2))
  agg[v].append((count,late,lat,[r[4]/1e6 for r in work],g))
 print('peak',max(r[1] for r in json.load(open(n+'.temp'))))
for v,rows in agg.items():
 counts,late,lat,work,g=zip(*rows)
 w=sum(work,[]);gg=sum(g,[])
 print(v,'fps',round(sum(counts)/(.49*len(rows)),2),'late',sum(late),len(gg),'tick95',q(sum(lat,[])),'gap99',q(gg,.99),'batch median/p95',round(st.median(w),3) if w else '-',q(w) if w else '-')
