import sys,json,collections,statistics as st,bisect
out=[]
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'))
 assert not d['issues'] and not d['rare']['faultCount']
 r=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert all(x[6]==4 for x in r)
 v=sorted(set(round(x[5]*1e6) for x in r if x[5]>0))
 done={round(x[5]*1e6):round(x[10]*1e6) for x in r if x[5]>0}
 q=d['choices']['rows'];t=[x[1] for x in q]
 assert t==sorted(t) and all(y[0]==x[0]+1 for x,y in zip(q,q[1:]))
 waits=d['trace']['intervals_us']
 lo=max(v[0]+50000,t[0]+50000,waits[0][1]+50000)
 hi=min(v[-1]-26000,t[-1]-50000)
 print(n,len(v),sum(y-x>12500 for x,y in zip(v,v[1:])),hi-lo,collections.Counter(tuple(x[2:4]) for x in q).most_common(4))
 for x,y in zip(v,v[1:]):
  if not lo<x<hi:continue
  a=[y-x>12500,y-x,done[y]-x]
  for off in range(-4,4):
   l=x+8333*off;h=l+8333
   sel=q[bisect.bisect_left(t,l):bisect.bisect_left(t,h)]
   busy=collections.Counter()
   for A,B,e,sat in waits:
    if A>=h or B<=l or sat:continue
    j=bisect.bisect_right(t,A)-1
    label=e if e!='rcs' else 'tier'+str(q[j][2]) if j>=0 and t[j+1]>=B-5 else 'other'
    busy[label]+=min(B,h)-max(A,l)
   a.append([sum(z[2]==0 for z in sel),sum(z[2]==2 for z in sel),*[busy[k] for k in ['tier0','tier2','other','ccs','bcs']]])
  out.append(a)
for b in [False,True]:
 g=[x for x in out if x[0]==b]
 if not g:continue
 print(b,len(g),'done',sum(x[2]<=0 for x in g),round(st.median(x[2] for x in g)))
 for i in range(8):
  print(i-4,*[(sum(x>0 for x in col),round(st.mean(col),2)) for col in zip(*(x[i+3] for x in g))])
