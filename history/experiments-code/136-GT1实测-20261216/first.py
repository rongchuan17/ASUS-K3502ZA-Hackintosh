from pathlib import Path
import json,statistics as st
for f in sorted(Path('..').glob('122-*/*[01].txt'))+sorted(Path('..').glob('125-*/p?.txt'))+sorted(Path('.').glob('mix?.txt')):
 if not f.stat().st_size:continue
 rows=[list(map(int,l.split())) for l in f.read_text().splitlines()]
 pre=str(f.with_suffix(''))
 d=json.load(open(pre+'-after.json'))
 if Path(pre+'-end.json').exists():d=json.load(open(pre+'-end.json'))
 W=d['trace']['intervals_us']
 P=d['phase']['events']
 def split(r):
  _,t,a,b,c,e,g,h=r
  return [(h-t)/1e6,(b-a)/1e6,(e-t)/1e6,(c-t)/1e6]
 t=rows[0][1]/1e3;h=rows[0][-1]/1e3
 print(f.stem,len(rows),*[list(map(lambda x:round(x,2),v)) for v in (split(rows[0]),[st.median(q) for q in zip(*map(split,rows[1:]))])],W[0][1]<t,P[0][0]<t,[max([b-a for a,b,k,s in W if t<b<h and k==eng]+[0]) for eng in ['rcs','ccs']])
