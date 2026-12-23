import glob,json,statistics as st
from pathlib import Path
for n in 'cd':
 p=next(Path('..').glob('127-*/'+n+'.txt'))
 rows=[list(map(int,l.split())) for l in p.read_text().splitlines()]
 scale=1/19.2
 items=[((b-a)*scale,(v-u)*scale) for l,h,g,L,H,G,a,b,x,y,u,v,i,*rest in rows if i>=4]
 for swap in [False,True]:
  costs=[]
  for big,small in items:
   old,late=(small,big) if swap else (big,small)
   # Synthetic, both ready for next decision. Original runs old then late.
   assert old>0 and late>0
   costs.append((late,-old,late-old,late+old))
  print(n,'late big' if swap else 'late small',*[round(st.median(q),2) for q in zip(*costs)])
