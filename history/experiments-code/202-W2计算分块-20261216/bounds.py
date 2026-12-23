from display import *
d=json.load(open(next(Path('..').glob('172-*/b-before.json'))))
c=extract(d)['ccs']
v=[r for r in display(d) if not r[6] and r[4] and r[5]>=8333 and r[1]>12500]
print('late exposed',len(v))
for parts in [1,2,4,8,16]:
 for cost in [0,100,250]:
  results=[]
  for x,gap,phase,u,remaining,end,depth,base in v:
   a,b=next((s,t) for s,t,_ in c if s<=x+phase<t)
   assert b==x+phase+remaining
   width=(b-a)/parts
   # Equal time, no new work ahead, first boundary strictly after RCS arrival.
   wait=width-(x+phase-a)%width
   results.append((base+wait+cost<8333,remaining-wait,base+wait+cost))
  print(parts,cost,'back in budget',sum(q[0] for q in results),'median recovered us',median(q[1]-cost for q in results))
print('zero wait upper bound',sum(r[7]<8333 for r in v))
