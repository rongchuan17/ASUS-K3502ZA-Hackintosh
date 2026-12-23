from depth import *
def read(n):
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 d=json.load(open(n+'-after.json'))
 events=sorted((t,k) for i,t,k,c in d['q7']['display']['rows'] if k in (2,6))
 seq=[];times=[];s=lo=0
 for t,k in events:
  s+=1 if k==2 else -1
  lo=min(lo,s)
  seq.append(s-lo);times.append(t)
 frames=[list(map(float,l.split())) for l in open(n+'.panel')]
 v=sorted(set(r[5]*1e6 for r in frames if r[5]>0))
 gaps=[a+8333 for a,b in zip(v,v[1:]) if b-a>12500]
 a=[]
 for j in range(1,13):
  z=[r for r in rows if r[0]==j]
  t=z[0][4]/1e3
  assert v[0]+50000<t<v[-1]-50000
  di=bisect_left(times,t)-1
  delay=[(r[5]-r[0])*1000 for r in frames if t<r[5]*1e6<t+50000]
  assert delay
  a.append((len(z),seq[di] if times[0]+50000<t<times[-1]-50000 else None,sum(t-50000<=x<t for x in gaps),sum(t<=x<t+50000 for x in gaps),st.median(delay),(z[0][12]-z[0][4])/1e6))
 return a
def summary(z):
 return [len(z),sum(x[2] for x in z),sum(x[3] for x in z),round(st.median(x[4] for x in z),2),round(st.median(x[5] for x in z),3)] if z else []
g=collections.defaultdict(list)
for c,w in zip(sys.argv[1::2],sys.argv[2::2]):
 x,y=read(c),read(w)
 assert [r[0] for r in x]==[r[0] for r in y]
 print(c,w,summary(x),summary(y))
 for a,b in zip(x,y):
  g['all'].append((a,b))
  if a[1]!=None and a[1]==b[1]:g['same'].append((a,b))
  for k,z in [('c',a),('w',b)]:g[k,z[1]].append(z)
for k,z in g.items():
 if isinstance(k,str):print(k,*[summary(rows) for rows in zip(*z)])
 else: print(k,summary(z))
