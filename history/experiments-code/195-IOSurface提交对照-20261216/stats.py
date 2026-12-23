import sys,statistics as st,collections
def summarize(path):
 rows=[list(map(int,l.split())) for l in open(path)]
 assert len(rows)==37 and rows[0][:2]==[-1,0]
 by=collections.defaultdict(dict)
 for i,(r,m,*x) in enumerate(rows[1:]):
  assert r==i//3 and m in range(3) and m not in by[r] and len(x)==6 and min(x)>=0 and sum(x[:4])==x[4]
  by[r][m]=[v/1000 for v in x]
 assert len(collections.Counter(tuple(r) for r in by.values()))==6
 assert set(collections.Counter(tuple(r) for r in by.values()).values())=={2}
 for m in range(3):
  vals=[r[m] for r in by.values()]
  print(m,'median us bind encode commit wait total verify',*[round(st.median(g),2) for g in zip(*vals)])
 for m,k in [(1,0),(2,1),(2,0)]:
  delta=[r[m][4]-r[k][4] for r in by.values()]
  print(m,'minus',k,'median us',round(st.median(delta),2),'positive',sum(v>0 for v in delta))
if __name__=='__main__':summarize(sys.argv[1])
