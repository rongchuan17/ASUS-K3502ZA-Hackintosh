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
  assert g<=min(a,u) and max(b,v)<=G and a<b and u<v and t<x<m and y==0 and k==(int(i%4 in [1,2]) ^ int(n=='d'))
  scale=(low+high)/2000
  z=[(fc-m)/1000,(f-t)/1000,(b-a)*scale,(u-b)*scale,(fb-t)/1000,(fa-t)/1000,(m-t)/1000,(x-t)/1000]
  print(i,k,*map(round,z))
  by[i//2][k:k]=[z]
 print('ccs delta',d['phase']['calls'][1]-json.load(open(n+'-ready.json'))['phase']['calls'][1])
 for begin in (0,2):
  for j,q in enumerate(zip(*[list(zip(*by[i])) for i in range(begin,12)])):
   dif=[y-x for x,y in q]
   print(begin,j,*[round(st.median(c)) for c in zip(*q)],round(st.median(dif)),sum(x<0 for x in dif))
