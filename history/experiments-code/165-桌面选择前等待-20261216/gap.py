from pathlib import Path
s=Path('callback.py').read_text().rsplit('  G[k].append',1)[0]
exec(s+"""
  end=x+v[0]
  if end>q[-1][1]-50:continue
  sels=[r for r in q if y<=r[1]<end]
  dominant=[r[1] for r in sels if r[2:4]==[0,1]]
  if not dominant:continue
  intervals=list(zip(dominant,dominant[1:]+[end]))
  l,r=max(intervals,key=lambda z:z[1]-z[0])
  sp=[(t-ext.get((t,e),age),t) for t,age,c,e,ok,chg in d['phase']['events'] if e=='rcs' and ok and not chg and (age<16383 or (t,e) in ext)]
  overlap=union(sp,l,r)
  other=[z for z in sels if l<z[1]<r]

  p0=[(u,w) for u,w in seq if l<u<=r+1]
  ev=[(t-l,age,ok,chg) for t,age,c,e,ok,chg in d['phase']['events'] if e=='rcs' and l<t<=r+150]
  wait=[(a0,b0) for a0,b0,e,sat in d['trace']['intervals_us'] if e=='rcs']
  if k==(True,True):print(Path(n).name,r-l,len(other),len(p0),r-p0[-1][0] if p0 else '-',union(wait,l,r),overlap,ev[:3])
''')
""".replace('  sp=',"  ext={(t,e):age for t,e,age,c in d['rare']['matches']}\n  sp="))
