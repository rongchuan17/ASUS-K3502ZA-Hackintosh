from display import *
import bisect,math
def percentile(a,f):
 return sorted(a)[math.ceil(f*len(a))-1]
def audit(d):
 jobs=extract(d);c=jobs['ccs'];q=d['q6']['rows']
 lo=max(q[0][1]+70,min(i for i,j,_ in c));hi=min(q[-1][1]-70,max(j for i,j,_ in c))
 times=[r[1] for r in q]
 assert times==sorted(times)
 samples=[]
 for x,y,cb in jobs['rcs']:
  if x<lo or y>hi:continue
  sel=q[bisect.bisect_left(times,x-70):bisect.bisect_right(times,x+70)]
  if len(sel)!=1 or sel[0][2:4]!=[0,1]:continue
  samples.append((x,y-x))
 assert all(a[1]<=b[0] for a,b in zip(c,c[1:]))
 ends=[j for i,j,_ in c]
 def residual(x):
  idx=bisect.bisect_right(ends,x)
  if idx<len(c) and c[idx][0]<=x:return ends[idx]-x
  return 0
 def score(shift):
  shifted=[(x,u,residual(lo+(x-lo+shift)%(hi-lo))) for x,u in samples]
  result=[]
  for fold in range(5):
   train=[u for x,u,z in shifted if (x-lo)*5//(hi-lo)!=fold and not z]
   ref=median(train)
   for x,u,z in shifted:
    if (x-lo)*5//(hi-lo)!=fold or not z:continue
    result.append((x,u,z,ref,abs(u-ref),abs(u-max(z,ref)),abs(u-z-ref)))
  return result
 v=score(0)
 print('eligible',len(samples),'exposed',len(v),'duration',hi-lo)
 for threshold in [0,1000,3000,5000]:
  sub=[r for r in v if r[2]>=threshold]
  if not sub:continue
  print('min residual',threshold,len(sub),'median, p90 absolute errors us',[(median(a),percentile(a,.9)) for a in list(zip(*sub))[4:]],'additive better than max',sum(r[-1]<r[-2] for r in sub))
 delta=[score(k*10000) for k in range(-100,101) if k]
 print('shifted additive median error range',min(median(r[-1] for r in u) for u in delta),max(median(r[-1] for r in u) for u in delta))
 print('baseline all medians',median(r[-1] for r in v),median(r[-2] for r in v))
 for shift in [-5000,-2000,-500,0,500,2000,5000]:
  u=score(shift);print('shift',shift,len(u),median(r[-1] for r in u))
if __name__=='__main__':audit(json.load(open(next(Path('..').glob('172-*/b-before.json')))))
