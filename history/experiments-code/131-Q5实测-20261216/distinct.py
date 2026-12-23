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
  if i<4:continue
  W=d['trace']['intervals_us']
  assert W[0][1]<t/1000
  assert u>b
  # only portions guaranteed outside test rendering
  gaps=[(m/1000,bound(a)[0]),(max(bound(b)[1],m/1000),bound(u)[0])]
  extra=sum(max(0,z-q) for q,z in gaps)
  hits=[];duration=(fc-m)/1000
  for A,B,e,sat in W:
   if e!='rcs' or sat:continue
   v0=sum(max(0,min(B,z)-max(A,q)) for q,z in gaps)
   if e=='rcs' and not sat and v0>0:hits.append((round(v0),B-A))
   if v0>=1800:
    matches=[(t0-age,t0,cost) for t0,age,cost,eng,ok,changed in events if eng=='rcs' and ok and not changed and age<16383 and cost<4095 and abs(t0-age-A)<500 and A<t0<=B]
    print('match',n,i,round(duration),len(matches),[(round(bound(a)[0]-t0),round(t1-bound(b)[1]),B-t1,cost) for t0,t1,cost in matches])
  by[duration>4500].append([duration,extra,sum(h[0] for h in hits)])
  if duration>4500:print(n,i,round(duration),round(extra),hits)
 for k,rows in by.items():print(k,len(rows),[round(st.median(q)) for q in zip(*rows)])
