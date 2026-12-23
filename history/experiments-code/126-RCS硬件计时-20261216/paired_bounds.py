import json,statistics as st,collections,sys
for n in sys.argv[1:]:
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 p=[(a[j],a[j+1],a[j+3]) for a in rows for j in (0,4)]
 low=max((l-b)/(g-y) for l,h,g in p for a,b,y in p if g>y)
 high=min((h-a)/(g-y) for l,h,g in p for a,b,y in p if g>y)
 assert 0<low<=high
 print('MHz',1000/high,1000/low)
 def bound(z):
  return (max(l+min((z-g)*low,(z-g)*high) for l,h,g in p)/1000,min(h+max((z-g)*low,(z-g)*high) for l,h,g in p)/1000)
 d=json.load(open(n+'-after.json'))
 assert not d['issues'] and d['session']==json.load(open('boot.json'))['session']
 events=d['phase']['events']; by=collections.defaultdict(list)
 assert events[0][0]*1000<rows[0][12] and d['phase']['snapshot_ns']>rows[-1][-2]
 for l,h,c0,g0,l1,h1,c1,g1,x,y,i,k,t,r,ks,ke,s,gs,ge,c,f,status in rows:
  if not x and not y:continue
  assert status==4 and g0<=x<y<=g1
  a,b=bound(x);j,m=bound(y)
  assert a<=b<j<=m
  cand=[(u,v,w) for u,v,w,e,ok,new in events if e=='rcs' and ok and not new and t/1000<u<c/1000+100 and abs(u-c/1000)<1000 and v<16383 and w<4095]
  if len(cand)!=1:continue
  u,v,w=cand[0]
  z=[(y-x)*low/1000,(y-x)*high/1000,v,u-m-1,u-j+1,c/1000-u,(y-x)*low/(1000*(v+1)),(ge-gs)/1000]
  by[k].append(z);print(i,k,*[round(q,4) for q in z])
 for k,rows in sorted(by.items()):
  print('SUMMARY',k,len(rows),[(round(min(q),3),round(st.median(q),3),round(max(q),3)) for q in zip(*rows)])
