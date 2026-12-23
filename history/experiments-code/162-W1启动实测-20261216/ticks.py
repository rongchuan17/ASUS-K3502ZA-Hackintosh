from depth import *
g=collections.defaultdict(list)
for n in ['cd0','cd1']:
 ts=sorted(float(l.split()[1])*1e6 for l in open(n+'.display') if l.startswith('T '))
 d=json.load(open(n+'-after.json')); p=d['q7']['push']['rows']
 assert not d['q7']['push']['excluded']
 for long,dep,s,c,_,_,_,t in events(n):
  if dep:continue
  i=bisect_right(ts,t+1000)
  if i>=len(ts) or ts[i]-t>50000 or not p[0][1]<t<t+16667<p[-1][1]:continue
  g[long,s>=8333].append((ts[i]-t,sum(t<=x<t+8333 for _,x,_,_ in p),c))
for k,v in g.items():print(k,len(v),[round(st.median(x)) for x in zip(*v)],'tick>12.5',sum(a>12500 for a,b,c in v),'no push',sum(b==0 for a,b,c in v))
