import json,statistics as st,collections,sys,ast
by=collections.defaultdict(list)
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'));a=json.load(open(n+'-ready.json'))
 print(n,d['issues'],d['observations'],d['rare']['faultCount'],d['gt1']['changed'],max(ast.literal_eval(next(l for l in open(n+'.log') if l.startswith('samples'))[8:])))
 assert not d['issues'] and d['session']==a['session']
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 assert len(rows)==264
 for i in range(24):
  r=rows[11*i:11*i+11];x=r[0];y=r[6];t=x[6];mode=x[1]
  assert all(z[0]==i and z[2]==j and z[10] and z[11] for j,z in enumerate(r))
  v=[x[4]-x[3],y[5]-x[5],t-y[5],x[8]-t,y[8]-t,r[-1][7]-t,x[12]-t,x[12]-x[3]]
  v=[round(z/1e3) for z in v];by[mode if i else -1].append(v)
  print(n,i,mode,*v)
for m,z in sorted(by.items()):print('med',m,len(z),*[round(st.median(q)) for q in zip(*z)])
