from activity import *
from coupled import extract
import bisect
def measure(path,snapshot):
 d=json.load(open(snapshot));assert not d['issues'] and not d['w2']
 ev=events(path)
 sel=d['q6']['rows'];st=[r[1] for r in sel]
 assert st==sorted(st)
 ages={t:t-x for x,t,h in extract(d)['rcs']}
 q=d['q8'];qt=[r[1] for r in q]
 assert qt==sorted(qt) and all(a[0]+1==b[0] for a,b in zip(q,q[1:]))
 v=collections.defaultdict(list)
 for a,b,c in jobs(ev[0]):
  if not st[0]<a<b<st[-1]:continue
  ends=[(t,u if u!=None else ages.get(t)) for _,t,u,h,ch in q[bisect.bisect_left(qt,b-1):bisect.bisect_right(qt,b+15)] if not ch]
  if len(ends)!=1 or not ends[0][1]:continue
  t,u=ends[0];s=t-u
  choices=sel[bisect.bisect_left(st,s-20):bisect.bisect_right(st,s+20)]
  if len(choices)!=1 or s>a+1:continue
  _,_,tier,bit,*_=choices[0]
  v[(c,tier,bit)].append((u,a-s,b-a,t-b,s,b))
 for key,r in sorted(v.items()):
  print(key,len(r),'p50 age,submit-to-I2A,I2A-to-A2I,callback',*[round(median(col),1) for col in list(zip(*r))[:4]],'pre>half',sum(x[1]>x[0]/2 for x in r),'pre>1ms',sum(x[1]>=1000 for x in r))
  if key[1]==0:
   print('pre max',max(x[1] for x in r),'pre p95',sorted(x[1] for x in r)[int(.95*len(r))])
 return v
if __name__=='__main__':measure(*sys.argv[1:])
