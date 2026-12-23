from pathlib import Path
from statistics import median
for file in sorted(Path('.').glob('*.dat')):
 rows=[list(map(float,r.split())) for r in file.read_text().splitlines()]
 for mode in range(5):
  x=[(a,b) for m,i,a,b in rows if m==mode]
  assert len(x)==20
  print(file,mode,*[round(median(z),2) for z in zip(*x)],round(median([b/a for a,b in x]),3),sum(b<a for a,b in x))
