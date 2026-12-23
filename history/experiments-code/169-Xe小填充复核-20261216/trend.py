from pathlib import Path
s=Path('desktop.py').read_text().replace("for n in ('ca0','cb1'):", "for n in ('ca0','cb1'):").split(' for k,v in sorted')[0]
exec(s+'''
 for k,v in sorted(groups.items()):
  strict=[r for r in v if r[2] and r[3]]
  for z in (v,strict):
   print(n,k,len(z),[sum(lo<=x[0]<hi for x in z) for lo,hi in [(0,1000),(1000,3000),(3000,5000),(5000,1e9)]])
''')
