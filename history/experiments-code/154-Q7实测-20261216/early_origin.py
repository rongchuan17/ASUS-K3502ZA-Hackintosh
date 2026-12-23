from timeline import *
groups=collections.defaultdict(list)
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'))
 ext={(t,e):age for t,e,age,c in d['rare']['matches']}
 spans=[(t-ext.get((t,e),age),t) for t,age,c,e,ok,changed in d['phase']['events'] if e=='rcs' and ok and not changed and (age<16383 or (t,e) in ext)]
 for r in extract(n):
  t=r['t']
  if t<spans[0][1]+40000 or t>spans[-1][1]-40000:continue
  sub=min([x for x in r[2] if x>=0]+[60000]);check=min([x for x in r[5] if x>=0]+[60000])
  if sub>=8333 or check-sub<=2000 or check>=30000:continue
  vals=[]
  for off in [-12000,-4000,0,4000,12000]:
   dur,x,y=max((min(b,t+check+off)-max(a,t+sub+off),a,b) for a,b in spans)
   vals.append(dur)
   if off==0:delta=(x-t-sub,t+check-y,check-sub,y-x)
  q=d['q6']['rows']
  if t+sub+delta[0]<q[0][1]+1000 or t+check>q[-1][1]-1000:continue
  a=t+sub+delta[0];b=t+check-delta[1]
  hits=[x for x in q if a-150<=x[1]<=a+1]
  match=len(hits)==1 and hits[0][2:4]==[0,1] and not any(a+1<x[1]<b-5 for x in q)
  rest=[x for x in q if b-5<=x[1]<t+check]
  if not match:continue
  u=hits[0][1];p=sorted(x[1] for x in d['q7']['push']['rows'])
  prev=max(x for x in p if x<=u)
  gap=[x for x in q if t<x[1]<u]
  groups[r['long']].append((u-t,u-prev,any(x[4]=='empty' for x in gap),any(x[4]=='no_credit_unprobed' for x in gap),sum(t<x<u for x in p),sum(x[2]==0 for x in gap)))
for k,v in sorted(groups.items()):
 print(k,len(v),'tier time',summary([x[0] for x in v]),'last push',summary([x[1] for x in v]),'empty credit',sum(x[2] for x in v),sum(x[3] for x in v),'pushes, prior high',*[st.median(c) for c in list(zip(*v))[4:]])
