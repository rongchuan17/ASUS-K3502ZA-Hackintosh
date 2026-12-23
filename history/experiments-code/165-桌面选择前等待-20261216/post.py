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
  G[k].append([end-y,len(dominant),r-l,overlap,len(other),r==end,any(z[4]=='empty' for z in other),sum(l<=u<r for u,w in seq)])
''')
""".replace('  sp=',"  ext={(t,e):age for t,e,age,c in d['rare']['matches']}\n  sp="))
for k,L in sorted(G.items()):
 print(k,len(L),[st.median(x) for x in zip(*L)],'busy majority',sum(r[3]*2>r[2] for r in L),'last',sum(r[5] for r in L),'empty',sum(r[6] for r in L))
