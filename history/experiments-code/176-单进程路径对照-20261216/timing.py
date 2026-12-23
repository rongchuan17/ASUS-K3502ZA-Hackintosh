import statistics as st,glob
for root in ('../175-*','.') :
 for p in sorted(glob.glob(root+'/*.panel')):
  rows=[list(map(float,l.split())) for l in open(p)]
  active=rows[24:120] if root!='.' else rows[24:184]
  cv=[float(l.split()[1]) for l in open(p[:-5]+'err') if l.startswith('T ')]
  dt=[(b[0]-a[0])*1000 for a,b in zip(active,active[1:])]
  def gaps(i):return sum(b[i]-a[i]>.0125 for a,b in zip(active,active[1:]))
  print(p.split('/')[-1],sum(active[0][0]-.001<=x<=active[-1][0] for x in cv)-len(active),*[gaps(j) for j in [0,1,7,2,4,5]],sum(r[7]-r[1]>.0125 for r in active))
