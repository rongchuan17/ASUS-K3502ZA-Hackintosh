import json,statistics as st,collections,sys
for n in sys.argv[1:]:
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 p=[(a[j],a[j+1],a[j+2]) for a in rows for j in (0,3)]
 low=max((l-b)/(g-y) for l,h,g in p for a,b,y in p if g>y)
 high=min((h-a)/(g-y) for l,h,g in p for a,b,y in p if g>y)
 assert 0<low<=high
 print('MHz',1000/high,1000/low)
 def bound(z):
  return (max(l+min((z-g)*low,(z-g)*high) for l,h,g in p)/1000,min(h+max((z-g)*low,(z-g)*high) for l,h,g in p)/1000)
 d=json.load(open(n+'-after.json'))
 assert not d['issues'] and d['session']==json.load(open('boot.json'))['session']
 events=d['phase']['events']; by=collections.defaultdict(list)
 assert len(rows)==24
 for l,h,g,L,H,G,a,b,x,y,u,v,i,k,t,m,r,fa,fb,fc,f,*rest in rows:
  assert g<=min(a,u) and max(b,v)<=G and a<b and u<v
  scale=(low+high)/2000
  if k==2:
   assert y==0
   start=x/1000-bound(a)[1] if x else None
   end=bound(b)[0]-fb/1000
   if x:assert t<x<m and x<fb<f
   print('compute',i,round(start) if start!=None else '-',round(end),int(bool(x) and start>0 and end>0))
  else:
   assert g<=x<y<=G
   print('render',i,round((x-b)*scale),round((y-x)*scale))
  z=[(b-a)*scale,(u-b)*scale,(v-u)*scale,(fc-m)/1000,(f-t)/1000,bound(u)[0]-m/1000,fc/1000-bound(v)[1],(fb-t)/1000]
  if i>=6:by[k].append(z)
 for k,z in sorted(by.items()):
  print(k,*[round(st.median(q)) for q in zip(*z)])
 print('ccs delta',d['phase']['calls'][1]-json.load(open(n+'-ready.json'))['phase']['calls'][1])
