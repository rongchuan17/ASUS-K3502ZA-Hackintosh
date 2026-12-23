from pathlib import Path
import re,statistics as st,sys,json
def summary(seq):
 return tuple(round(v,3) for v in [st.median(seq),st.mean(seq),max(seq)])
for n in sys.argv[1:]:
 log=Path(n+'.err').read_text()
 print(n,re.search(r'CROSS .*',log)[0])
 rows=[list(map(int,l.split())) for l in Path(n+'.txt').read_text().splitlines()]
 d=json.load(open(n+'-after.json'))
 print('ccs calls',d['phase']['calls'][1]-json.load(open(n+'-ready.json'))['phase']['calls'][1])
 for t in (0,1):
  print('omit',t,*[summary([(r[y]-r[x])/1e6 for r in rows[t:]]) for x,y in [(2,3),(1,5),(1,4),(1,6),(1,7)]])
 if Path(n+'.panel').exists():
  lines=[list(map(float,l.split())) for l in Path(n+'.panel').read_text().splitlines()]
  assert all(x[6]==4 for x in lines)
  shown=sorted(set(x[5]*1e9 for x in lines if x[5]>0))
  for lo,hi in [(rows[0][1],rows[-1][7]),(rows[0][1]-1e8,rows[-1][7]+1e8)]:
   assert shown[0]<lo<hi<shown[-1]
   gaps=[(b-a)/1e6 for a,b in zip(shown,shown[1:]) if lo<=a<hi]
   print('panel',len(gaps),sum(x>12.5 for x in gaps),summary(gaps))
