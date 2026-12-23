from pathlib import Path
import collections,json,statistics as st
def analyze(n):
 d=json.load(open(n+'.json'))
 assert d['session']==json.load(open('boot.json'))['session'] and not d['issues']
 wait=d['trace']['intervals_us']
 q=collections.defaultdict(list)
 for l in open(n+'.ws'):
  if l.startswith('R '):
   _,a,b,i,t,g=l.split()
   if i=='0':q[int(t)/1000].append((int(a)/1000,int(b)/1000,int(g)/1000))
 left=min(v[1] for v in wait)+50000
 right=d['trace']['snapshot_ns']/1e3-50000
 out=[];miss=collections.Counter()
 for t,v in q.items():
  if not left<t<right:miss['outside']+=1;continue
  z=[(a,b) for a,b in zip(v,v[1:]) if a[2]<b[2]]
  if len(z)!=1:miss['other']+=1;continue
  a,b=z[0]
  if b[1]-a[0]>3500 or v[0][1]-t>3500 or v[0][1]<t:miss['sampling']+=1;continue
  if a[0]-t<=12500<b[1]-t:miss['uncertain']+=1;continue
  ages=[max([t+dt-x for x,y,k,sat in wait if not sat and k==e and x<t+dt<y]+[0]) for e in ('ccs','rcs','bcs') for dt in (-33000,0,33000)]
  out.append((a[0]-t>12500,b[1]-t,*ages))
 print(n,len(q),dict(miss),len(out),sum(x[0] for x in out))
 return out
for names in [('hot','active'),('verify','w1','w2','w3')]:
 data=sum([analyze(n) for n in names],[])
 for age in [0,3000]:
  for i in [2,3,4,6,9]:
   print('age',age,i,*[tuple([len(v),sum(r[0] for r in v)]) for v in [[r for r in data if (r[i]>age)==f] for f in (True,False)]])
