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
  assert g<=min(a,x,u) and max(b,y,v)<=G and a<b and x<y and u<v
  scale=(low+high)/2000
  z=[(b-a)*scale,(y-x)*scale,max(0,min(y,b)-max(x,a))*scale,(x-a)*scale,(u-b)*scale,(u-y)*scale,(v-u)*scale,(fc-m)/1000,(f-t)/1000,bound(u)[0]-m/1000,fc/1000-bound(v)[1]]
  print(i,k,*map(round,z))
  if i>=6:by[k].append(z)
 for k,z in sorted(by.items()):
  print(k,*[round(st.median(q)) for q in zip(*z)])
