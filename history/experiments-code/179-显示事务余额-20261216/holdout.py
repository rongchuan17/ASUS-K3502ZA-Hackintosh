import json,glob,statistics as st,collections
g=collections.defaultdict(list)
for f in sorted(glob.glob('../175-*/*.panel')+glob.glob('../176-*/*.panel')):
 r=[list(map(float,l.split())) for l in open(f)]
 dat=json.load(open(f[:-6]+'-after.json'))['q7']['display']
 a=sorted((t,k) for _,t,k,c in dat['rows'])
 assert all(y[0]==x[0]+1 for x,y in zip(dat["rows"],dat["rows"][1:]))
 level=0;depth={}
 for t,k in a:
  level+=(k==2)-(k==6)
  if k==6:depth[t]=level
 low=min(depth.values());print(f.split("/")[-1],low,max(depth.values())-low)
 for i in range(24,120 if "175-" in f else 184):
  prev=r[i-1][5]*1e6;now=r[i][5]*1e6
  def signal(t):return min((x for x,k in a if k==3),key=lambda x:abs(x-t))
  x=signal(prev);y=signal(now)
  assert abs(x-prev)<2000 and abs(y-now)<2000
  assert all(sum(abs(t-point)<=100 and k==kind for t,k in a)==1 for kind in (3,6) for point in (prev,now))
  assert not any(k==3 and x<t<y for t,k in a)
  submit=[t-x for t,k in a if x<t<y and k==2]
  checks=[t-x for t,k in a if x<t<y and k==5]
  g[depth[min(depth,key=lambda t:abs(t-prev))]-low,now-prev>12500].append((submit,checks))
for k,l in g.items():
 print(k,len(l),collections.Counter(len(s) for s,c in l),collections.Counter(len(c) for s,c in l))
 for z in [0,1]:
  v=[r[z][0] for r in l if r[z]]
  print(z,len(v),st.median(v) if v else None,[sum(a<=t<b for t in v) for a,b in zip([0,4000,6000,8000,8333],[4000,6000,8000,8333,100000])])
