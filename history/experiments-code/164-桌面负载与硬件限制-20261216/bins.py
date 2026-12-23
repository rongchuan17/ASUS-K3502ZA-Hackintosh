from summary import *
d=json.load(open(sys.argv[2]))
q=d['phase'];ev=q['events'];print('coverage s',ev[0][0]/1e6,ev[-1][0]/1e6)
long={(t,e):a for t,e,a,c in d['rare']['matches']}
g=collections.defaultdict(list)
for a,b in zip(x,x[1:]):
 l=a['sensorEnd']/1000;r=b['sensorEnd']/1000
 if ev[0][0]>=l or q['snapshot_ns']/1000<r:continue
 values=[long.get((t,e),age) for t,age,c,e,ok,chg in ev if l<t<=r and e=='rcs' and ok and not chg and (age<16383 or (t,e) in long)]
 k='GPU LIMIT ICCMAX/PL4/OTHER';delta=b[k]-a[k]
 assert delta>=0
 watts=[((b[z]-a[z])%2**32)*1e6/2**a['unit']/(r-l) for z in ('pkg','ia','gt')]
 g[bool(delta)].append([*watts,b['temperature'],len(values),st.median(values) if values else None,max(values) if values else None,sum(v>5000 for v in values)])
for k,L in g.items():
 print('increased',k,'n',len(L),'medians',[round(st.median([t for t in a if t!=None] or [0]),2) for a in zip(*L)],'RCS >5ms / samples',sum(v[-1] for v in L),sum(v[4] for v in L))
