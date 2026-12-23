import statistics as st,sys,json
def read(n):
 for suffix in ('before','after'):
  d=json.load(open(n+'-'+suffix+'.json'))
  assert not d['issues'] and not d['rare']['faultCount']
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 assert len(rows)==20 and sum(r[1]*2 for r in rows)==648
 for t,count,size,enc,end,peak,blocks,start,prep,finish in rows:
  assert prep-start==enc and finish-start==end and blocks==([2,2,2,6,6][t%5] if n.startswith('x') else count*2)
 return rows
for label in 'bx':
 rows=[r for k in sys.argv[1:] for r in read(label+k)]
 print(label,sum(r[6] for r in rows),max(r[5] for r in rows))
 for i in range(5):
  g=[r for r in rows if r[0] and r[0]%5==i]
  print(*g[0][1:3],len(g),*[round(st.median(r[j] for r in g)/1e6,3) for j in (3,4)])
