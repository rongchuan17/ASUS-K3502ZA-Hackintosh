from pathlib import Path
s=Path('audit.py').read_text().split('for names in')[0]
s=s.replace('out.append((a[0]-t>12500,b[1]-t,*ages))','''overlaps=[(t-x,y-t) for x,y,k,sat in wait if k=="ccs" and x<t<y and not sat]
  if len(overlaps)>1:continue
  age,remaining=overlaps[0] if overlaps else (0,0)
  out.append((a[0]-t>12500,b[1]-t,age,remaining,b[1]-t-remaining,b[2]-a[2],ages[4]))''')
exec(s)
for names in [('hot','active'),('verify','w1','w2','w3')]:
 data=sum([analyze(n) for n in names],[])
 for mode in range(4):
  rows=[r for r in data if int(r[2]>0)+2*int(r[6]>0)==mode]
  if rows:print('engines',mode,len(rows),sum(r[0] for r in rows),*[round(st.median(v)) for v in list(zip(*rows))[1:]])
 for low,hi in [(-1,0),(0,3000),(3000,8333),(8333,16000),(16000,1e9)]:
  rows=[r for r in data if low<r[3]<=hi]
  if rows:print('remaining',low,hi,len(rows),sum(r[0] for r in rows),*[round(st.median(v)) for v in list(zip(*rows))[1:]])
