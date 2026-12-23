import glob,collections,bisect,statistics as st,json,sys
obs={};links=collections.defaultdict(list)
for f in sys.argv[1:]:
 d=json.load(open(f+'.json'));q=d['choices']['rows'];assert not d['issues']
 assert all(x[1]<y[1] for x,y in zip(q,q[1:]))
 for x in q:obs[x[0]]=x
 ts=collections.defaultdict(set)
 for l in open(f+'.ws'):
  if l.startswith('R '):
   _,a,b,i,t,g=l.split();ts[i].add(int(t)/1000)
 for i,s in ts.items():
  for t in sorted(s)[1:]:
   if not q[0][1]+5000<t<q[-1][1]-5000:continue
   for p in (1,12):
    ticks=[x[1] for x in q if x[3]==p]
    if ticks:links[f[0],i,p].append([min(abs(t+shift-x) for x in ticks) for shift in (-4000,0,4000)])
for k,v in links.items():
 if len(v)>10:print(k,len(v),*[sum(x<250 for x in col) for col in zip(*v)])
events={}
for f in sys.argv[1:]:
 d=json.load(open(f+'.json'))
 for t,a,c,e,ok,new in d['phase']['events']:
  if e=='rcs' and ok and not new and a<16383 and c<4095:events[t]=a
r=sorted(obs.values());ticks=[x[1] for x in r];z=collections.defaultdict(list)
for t,a in events.items():
 s=t-a
 if not ticks[0]<s<ticks[-1]:continue
 j=bisect.bisect_left(ticks,s)
 cand=[x for x in r[j-1:j+1] if 0<=s-x[1]<150]
 if len(cand)!=1:continue
 x=cand[0];z[tuple(x[2:4])].append((s-x[1],a))
for k,v in z.items():print('csb',k,len(v),[(min(c),st.median(c),max(c)) for c in zip(*v)])
