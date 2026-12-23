from pathlib import Path
from collections import defaultdict,Counter
from statistics import median
from bisect import bisect_left,bisect_right
import sys
def load(tag):
 owners={};samples=defaultdict(list);done=False
 for l in open(tag+'.queues'):
  p=l.strip().split()
  if p[0]=='N':
   k=int(p[2]);name=' '.join(p[3:])
   assert owners.setdefault(k,name)==name
  elif p[0]=='Q':
   x,y,k,a,b,last=map(int,p[1:])
   assert k in owners and x<=y and 0<=last<=x
   samples[k].append((x/1000,y/1000,a/1000,b/1000,last/1000))
  elif p[0]=='END':done=True
  else:assert p[0]=='D'
 assert done
 return owners,samples
def changes(samples):
 for k,z in samples.items():
  for (x0,y0,a0,b0,_),(x,y,a,b,last) in zip(z,z[1:]):
   if a>a0 and last-100<=a<=y+100:yield a,k
def summary(tag):
 owners,samples=load(tag);ct=Counter(k for t,k in changes(samples))
 for k,n in ct.most_common():
  z=samples[k]
  print(k,owners[k],len(z),n,'GPU ms',round((z[-1][3]-z[0][3])/1000,2),'first-last',int(z[0][0]),int(z[-1][0]))
 print('total',len(owners),len(ct),sum(ct.values()))
if __name__=='__main__':summary(sys.argv[1])
