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
  q=d['choices']['rows']
  picks=[r for r in q if t/1000<=r[1]<=f/1000]
  pair=[r for r in picks if r[3]==8]
  assert len(pair)==2
  first,marker=pair
  gaps=[(m/1000,bound(a)[0]),(max(bound(b)[1],m/1000),bound(u)[0])]
  def fmt(r):return (r[2],r[3],round(r[1]-m/1000),r[4])
  extra=[(round(A-m/1000),B-A,[fmt(r) for r in q if A-600<r[1]<A+30]) for A,B,e,sat in d['trace']['intervals_us'] if e=='rcs' and not sat and sum(max(0,min(B,z)-max(A,q)) for q,z in gaps)>1800]
  print(i,round((fc-m)/1000),round(bound(a)[0]-first[1]),round(bound(u)[0]-marker[1]),[fmt(r) for r in picks if r[3]!=15],extra)
 print('repeat',d['choices']['repeats'])
 for i,*_ in d['choices']['repeats']:print([r for r in q if abs(r[0]-i)<=3])
