import statistics as st,sys,collections,json
G=collections.defaultdict(list)
for n in sys.argv[1:]:
 z=list(map(json.loads,open(n+'.jsonl')))
 assert len(z)==26
 frames=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert all(r[6]==4 for r in frames)
 t=sorted(set(r[5]*1e9 for r in frames if r[5]>0))
 d=json.load(open(n+'-after.json'))
 assert not d['issues'] and not d['rare']['faultCount']
 k='GPU LIMIT ICCMAX/PL4/OTHER'
 print(n,len(t),z[0][k],z[-1][k],collections.Counter(r['gt_cur_floor_mhz'] for r in z),collections.Counter(r['GPU LIMIT THERMAL'] for r in z))
 for a,b in zip(z,z[1:]):
  l,r=a['sensorEnd'],b['sensorEnd']
  if not t[0]+2e8<l<r<t[-1]:continue
  delta=b[k]-a[k];assert delta>=0
  gaps=[y-x for x,y in zip(t,t[1:]) if l<=x<r]
  gt=(b['gt']-a['gt'])%2**32*1e9/2**b['unit']/(r-l)
  v=[age for ts,age,c,e,ok,chg in d['phase']['events'] if l<=ts*1e3<r and e=='rcs' and ok and not chg and 2000<=age<16383]
  G[n,bool(delta)].append([len(gaps),sum(g>12500000 for g in gaps),gt,b['temperature'],st.median(v) if v else None])
for k,L in G.items():
 print(k,len(L),sum(v[0] for v in L),sum(v[1] for v in L),*[round(st.median(v for v in a if v!=None),2) for a in list(zip(*L))[2:]])
