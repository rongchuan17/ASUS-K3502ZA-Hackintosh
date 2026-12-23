import statistics as st,json
g=[]
for seq in '01':
 def batch(name):
  r=[list(map(int,l.split())) for l in open(name+seq+'.txt')]
  assert len(r)==212
  return [next(x for x in r if x[0]==i) for i in range(1,13)]
 for p,r in zip(batch('p'),batch('r')):
  assert p[1]^r[1]==2
  a,b=sorted((p,r),key=lambda x:x[1])
  if a[1]:continue
  g.append([(a[12]-a[4]-b[12]+b[4])/1e6,(a[12]-a[15]-b[12]+b[15])/1e6,a[16]-b[16]])
for v in zip(*g):print(len(v),sum(i>0 for i in v),round(st.median(v),3),round(min(v),3),round(max(v),3))
