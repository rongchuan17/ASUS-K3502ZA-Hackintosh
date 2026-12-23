from result import *
for u,v in [('b0','x0'),('b2','x2')]:
 if v not in sys.argv:continue
 by=collections.defaultdict(list)
 a,b=[[list(map(int,l.split())) for l in open(n+'.txt')] for n in (u,v)]
 for i,j in zip(a,b):
  assert i[:3]==j[:3]
  if i[0]>=5:by[tuple(i[1:3])].append(((i[3]-j[3])/1e6,(i[4]-j[4])/1e6))
 for k,L in sorted(by.items()):print(u,k,'wins and median advantage',[(sum(x>0 for x in c),round(st.median(c),4)) for c in zip(*L)])
