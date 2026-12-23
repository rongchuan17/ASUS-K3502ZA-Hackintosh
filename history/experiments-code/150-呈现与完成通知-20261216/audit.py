from observed import *
for name in ['b3','b5','x5','x6','b6','b7','b8']:
 for when in ['before','ready','after']:
  d=json.load(open(name+'-'+when+'.json'))
  assert d['session']==ref['session'] and not d['issues'] and not d['rare']['faultCount'] and d['observations']==ref['observations'] and track(d)==track(ref)
 print(name,d['time'],d['gt1']['changed'],len(Path(name+'.txt').read_text().splitlines()))
def rows(n):
 return [list(map(int,l.split())) for l in Path(n+'.txt').read_text().splitlines()][1:]
for i in range(5):
 pairs=[(r,s) for b,x in [('b5','x5'),('b8','x6')] for r,s in zip(rows(b),rows(x)) if r[0]%5==i]
 assert all(r[:3]==s[:3] for r,s in pairs)
 print(i,len(pairs),*[sum(r[j]>s[j] for r,s in pairs) for j in [3,4]])
