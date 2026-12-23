from pairs import *
for pat,files in [('184-*',['boot','b0-before','ambient0','ambient1','ambient2']),('185-*',['b0-before','w0-after','w1-after']),('190-*',['x0-before','bs-before'])]:
 base=next(Path('..').glob(pat))
 unique={}
 for name in files:
  path=base/(name+'.json')
  for r in jobs(path):unique[r[:2]]=r
 show(pat,list(unique.values()))
