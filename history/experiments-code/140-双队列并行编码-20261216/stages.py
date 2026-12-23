from statistics import median
for name in ['b3','p3','p4','b4']:
 rows=[list(map(int,r.split())) for r in open(name+'.txt')]
 for i in [7,11,15]:
  r=[a for a in rows if a[0]==i]
  times=[r[0][4],r[0][6],r[31][7],r[-1][7],r[-1][12]]
  print(name,i,*[round((b-a)/1e6,3) for a,b in zip(times,times[1:])],round((times[-1]-times[1])/1e6,3))
