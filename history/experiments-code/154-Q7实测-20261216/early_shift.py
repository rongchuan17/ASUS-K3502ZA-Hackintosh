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
  groups[r['long']].append((*vals,*delta))
for k,v in sorted(groups.items()):
 print(k,len(v),[sum(x[i]>2000 for x in v) for i in range(5)],'median start offset, end offset, check gap, RCS age',*[st.median(c) for c in list(zip(*v))[5:]])
