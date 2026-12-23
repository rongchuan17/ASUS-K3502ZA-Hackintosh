import statistics as st,sys,ast,json,collections
from pathlib import Path
g=collections.defaultdict(list)
def load(n):
 d=json.load(open(n+'-after.json'))
 assert not d['issues'] and not d['observations'] and not d['rare']['faultCount']
 r=[list(map(int,l.split())) for l in open(n+'.txt')]
 assert len(r)==20
 for i,x in enumerate(r):
  assert x[0]==i
  used=((x[2]+126)//64)*64
  cap=65664//used
  expected=2*((x[1]+cap-1)//cap) if n.startswith('x') else 2*x[1]
  assert x[-1]==expected and x[-2]==65664*expected
 print(n,'calls',sum(x[1]*2 for x in r),'total ms',round(sum(x[4] for x in r[1:])/1e6,3),'GT1',d['gt1']['changed'])
 return r
for b,x in zip(sys.argv[1::2],sys.argv[2::2]):
 for a,c in zip(load(b)[1:],load(x)[1:]):
  assert a[:3]==c[:3]
  g[tuple(a[1:3])].append((a,c))
for k,z in sorted(g.items()):
 print(k,len(z),z[0][0][-1],z[0][1][-1])
 for j in [3,4]:
  print(j,*[round(st.median(y[h][j] for y in z)/1e3,1) for h in (0,1)],sum(a[j]>b[j] for a,b in z))
for path in Path('.').glob('*.log'):
 for l in path.read_text().splitlines():
  if ' samples [' in l:print(l.split()[0],'peak',max(ast.literal_eval(l.split('samples ')[1])))
