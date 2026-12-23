import statistics as st,sys,json,collections,math
def q(v,p=.95):return round(sorted(v)[math.ceil(p*len(v))-1],3)
for skip in (0,5):
 groups=collections.defaultdict(list)
 for n in sys.argv[1:]:
  assert sorted(n)==list('0123')
  for s in ('before','after'):
   d=json.load(open(n+'-'+s+'.json'));assert not d['issues'] and not d['rare']['faultCount']
  rows=[list(map(float,l.split())) for l in open(n+'.panel')]
  assert len(rows)>=196 and all(r[6]==4 for r in rows)
  for i,m in enumerate(n):
   start=24+i*40+skip; a=rows[start:64+i*40]
   times=[r[5] for r in rows[start-1:64+i*40]]
   assert min(times)>0 and times==sorted(set(times))
   dt=[(y-x)*1e3 for x,y in zip(times,times[1:])]
   def col(j,k):return [(r[j]-r[k])*1000 for r in a]
   groups[m].append((dt,col(5,0),col(2,7),col(7,1),col(1,0),col(4,3)))
   if not skip:print(n,m,round(1000/st.mean(dt),2),sum(x>12.5 for x in dt),q(col(2,7),.5),q(col(7,1),.5))
 for m in sorted(groups):
  dt,lat,enc,acq,main,gpu=[sum(t,[]) for t in zip(*groups[m])]
  print('skip',skip,m,'fps',round(1000/st.mean(dt),2),'late',sum(g>12.5 for g in dt),len(dt),'tick95',q(lat),'enc',q(enc,.5),q(enc),'acq',q(acq,.5),q(acq),'main',q(main,.5),'gpu',q(gpu,.5))
