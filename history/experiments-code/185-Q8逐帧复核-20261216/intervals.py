from collections import defaultdict
import sys,statistics as st
def extract(n):
 q=defaultdict(list)
 for l in open(n+'.ws'):
  if l.startswith('CLIENT '):assert 'WindowServer' in l
  if l.startswith('R '):
   a,b,i,t,g=map(int,l.split()[1:])
   if g>=0 and t>0:q[i].append((a/1000,b/1000,t/1000,g/1000))
 main,aux=sorted(q,key=lambda i:len(set(x[2] for x in q[i])),reverse=True)[:2]
 assert main==0 and aux==1
 from bisect import bisect_right
 m=q[main];w=q[aux]
 mt=sorted(set(x[2] for x in m))
 for i,(a,b,t,g) in enumerate(w):
  if not i or t<=w[i-1][2] or t<w[i-1][1] or b-t>1800:continue
  j=bisect_right(mt,t)
  if j>=len(mt):continue
  end=mt[j]
  if not 500<end-t<12000:continue
  z=[o for o in m if t-2200<o[0]<end+2200]
  if not z or z[0][1]>=t or z[-1][0]<=end or max(u[1]-v[0] for v,u in zip(z,z[1:]))>2500:continue
  latest=[r for r in w[i:] if r[1]<end]
  if not latest or latest[-1][2]!=t:continue
  updated=[o for o in latest if o[3]>w[i-1][3]]
  if not updated:continue
  u=updated[0]
  mid=[r for r in z if u[1]<r[0] and r[1]<end]
  yield end-t,u[1]-t,end-u[1],u[3]-w[i-1][3],u[0]>a,bool(mid and mid[-1][2:]==z[0][2:]),t,end
if __name__=='__main__':
 for n in sys.argv[1:]:
  L=list(extract(n))
  for late in (False,True):
   v=[row for row in L if (row[0]>=5000)==late]
   if v:print(n,late,len(v),[round(st.median(c),2) for c in list(zip(*v))[:4]],sum(r[4] for r in v),sum(r[5] for r in v))
