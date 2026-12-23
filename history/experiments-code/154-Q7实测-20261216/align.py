from timeline import *
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'))
 ext={(t,e):age for t,e,age,c in d['rare']['matches']}
 spans=[(t-ext.get((t,e),age),t) for t,age,c,e,ok,changed in d['phase']['events'] if e=='rcs' and ok and not changed and (age<16383 or (t,e) in ext)]
 groups=collections.defaultdict(list)
 for r in extract(n):
  t=r['t']
  if t<spans[0][1]+40000 or t>spans[-1][1]-40000:continue
  sub=min([x for x in r[2] if x>=0]+[60000]);check=min([x for x in r[5] if x>=0]+[60000])
  if check<sub or check>=60000:continue
  key=(r['long'],check-sub>2000)
  groups[key].append((sub,check,*[min([abs(t+check+off-y) for x,y in spans]) for off in (-2000,0,2000)],max([max(0,min(y,t+check)-max(x,t+sub)) for x,y in spans])))
 for k,v in sorted(groups.items()):
  print(n,k,len(v),'near',*[sum(r[i]<250 for r in v) for i in [2,3,4]],'overlap>2ms',sum(r[5]>2000 for r in v),'median overlap',st.median(r[5] for r in v))
