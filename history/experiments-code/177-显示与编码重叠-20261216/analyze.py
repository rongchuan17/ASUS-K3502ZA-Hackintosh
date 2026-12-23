import statistics as st,sys,json,math,collections
def q(v,p=.5):return round(sorted(v)[math.ceil(len(v)*p)-1],3)
for skip in [0,6]:
 g=collections.defaultdict(list)
 for n in sys.argv[1:]:
  assert sorted(n[1:])==list('EPS')
  d=json.load(open(n+'-after.json'));assert not d['issues'] and not d['rare']['faultCount']
  w=d['trace']['intervals_us']
  rows=[list(map(float,l.split())) for l in open(n+'.panel')]
  assert len(rows)>=180 and all(r[6]==4 for r in rows)
  assert w[0][0]<rows[24][0]*1e6 and d['trace']['snapshot_ns']>rows[167][5]*1e9
  for i,m in enumerate(n[1:]):
   a=24+48*i+skip;b=72+48*i
   data=[]
   for r,prev in zip(rows[a:b],rows[a-1:b-1]):
    assert r[5]>prev[5]>0 and r[1]<=r[12]<=r[13]<=r[2] and r[1]<=r[14]<=r[7]<=r[2]
    over=max(0,min(r[7],r[13])-max(r[14],r[12]))
    if m!='P':assert not over
    data.append([1000*x for x in (r[5]-prev[5],r[5]-r[0],r[2]-r[1],r[13]-r[12],r[7]-r[14],over,r[1]-r[0],r[4]-r[3])])
   g[m].extend(data)
   if not skip:
    dt,lat,prep,enc,acq,over,main,gpu=zip(*data)
    waits=[(t-s,e) for s,t,e,_ in w if rows[a][0]*1e6<=t<rows[b][0]*1e6]
    print(n,m,round(1000/st.mean(dt),2),sum(x>12.5 for x in dt),q(prep),q(over),[sum(e==eng for _,e in waits) for eng in ['rcs','ccs','bcs']],max([t for t,_ in waits] or [0]))
 for m,v in g.items():
  dt,lat,prep,enc,acq,over,main,gpu=zip(*v)
  print('skip',skip,m,round(1000/st.mean(dt),2),sum(x>12.5 for x in dt),len(v),'lat95',q(lat,.95),'prep',q(prep),q(prep,.95),'encode',q(enc),'acq',q(acq),'over',q(over),sum(x>0 for x in over),'main',q(main),'gpu',q(gpu))
