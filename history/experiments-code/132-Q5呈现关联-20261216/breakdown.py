exec(open('profile.py').read().split('for b in [False,True]:')[0])
for lag in range(-4,4):
 for flag in [False,True]:
  g=[x[7+lag] for x in out if x[0]==flag]
  print(lag,flag,len(g),sum(c[0]<3 for c in g),sum(c[0]==0 for c in g),sum(c[2]>0 for c in g),sum(c[3]>0 for c in g))
