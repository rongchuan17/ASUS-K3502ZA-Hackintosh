import statistics as st,sys,json,collections,math
def q(v,p=.95):return round(sorted(v)[math.ceil(p*len(v))-1],3)
groups=collections.defaultdict(list)
for n in sys.argv[1:]:
 for s in ('before','after'):
  d=json.load(open(n+'-'+s+'.json'));assert not d['issues'] and not d['rare']['faultCount']
 rows=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert len(rows)>=132 and all(r[6]==4 for r in rows)
 a=rows[24:120]
 times=[r[5] for r in a if r[5]>0]
 assert len(times)>60 and times==sorted(set(times))
 dt=[(y-x)*1e3 for x,y in zip(times,times[1:])]
 def col(i,j):return [(r[i]-r[j])*1000 for r in a if r[i]>0]
 lat=col(5,0);enc=col(2,7);acq=col(7,1);commit=col(8,2)
 print(n,len(times),round(1000/st.mean(dt),2),sum(g>12.5 for g in dt),'p95gap',q(dt),'tick95',q(lat),'enc',q(enc,.5),q(enc),'acq',q(acq,.5),q(acq),'commit',q(commit))
 groups[n[0]].append((dt,lat,enc,acq,commit))
for v,ls in groups.items():
 dt,lat,enc,acq,commit=[sum(t,[]) for t in zip(*ls)]
 print(v,'fps',round(1000/st.mean(dt),2),'late',sum(g>12.5 for g in dt),len(dt),'tick95',q(lat),'enc',q(enc,.5),q(enc),'acq',q(acq,.5),q(acq),'commit',q(commit))
