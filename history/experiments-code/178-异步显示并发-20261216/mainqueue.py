import collections,sys,math
def q(v,p):return round(sorted(v)[math.ceil(len(v)*p)-1],3)
g=collections.defaultdict(list)
for n in sys.argv[1:]:
 t=[list(map(float,l.split()[1:])) for l in open(n+'.err') if l.startswith('T ')]
 rows=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert len(rows)>=180 and all(0<x<=y for x,y in t)
 for i,m in enumerate(n[1:]):
  lo=24+i*48;hi=lo+48
  values=[1000*(y-x) for x,y in t if rows[lo][1]<=x<rows[hi][1]]
  assert values
  g[m].extend(values)
  print(n,m,len(values),*[q(values,p) for p in [.5,.95,1]])
for m,v in g.items():
 print(m,len(v),*[q(v,p) for p in [.5,.95,1]],sum(x>8.333 for x in v))
