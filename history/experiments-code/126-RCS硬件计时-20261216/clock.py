import sys,statistics as st,collections,json
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'))
 assert not d['issues'] and d['session']==json.load(open('boot.json'))['session']
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 events=d['phase']['events']
 assert events[0][0]*1000<rows[0][12] and d['phase']['snapshot_ns']>rows[-1][-2]
 rates=[];by=collections.defaultdict(list)
 for l,h,c0,g0,l1,h1,c1,g1,x,y,i,k,t,r,ks,ke,s,gs,ge,c,f,status in rows:
  assert status==4 and l<=h<=t<=f<=l1<=h1 and g0<g1
  rates.append(2000*(g1-g0)/(l1+h1-l-h))
  if not g0<=x<y<=g1: print('out of range',i,g0,x,y,g1);continue
  def clock(z):return (l+h+(l1+h1-l-h)*(z-g0)/(g1-g0))/2000
  a,b=clock(x),clock(y)
  cand=[(u,v,w) for u,v,w,e,ok,new in events if e=='rcs' and ok and not new and t/1000<u<c/1000+100 and abs(u-c/1000)<1000 and v<16383 and w<4095]
  print(i,k,round(a-t/1000),round(b-a),round(c/1000-b),round(rates[-1],4),max(h-l,h1-l1)//1000,len(cand))
  if len(cand)!=1:continue
  u,v,w=cand[0]
  by[k].append([a-(u-v),b-a,u-b,c/1000-u,v,w,(ge-gs)/1000,max(h-l,h1-l1)/1000])
 print('MHz',min(rates),st.median(rates),max(rates))
 for k,z in sorted(by.items()):print(k,len(z),[(round(min(q),1),round(st.median(q),1),round(max(q),1)) for q in zip(*z)])
