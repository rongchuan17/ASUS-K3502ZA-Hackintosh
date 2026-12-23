from arrival import *
from owners import load,changes
owners,samples=load(sys.argv[1])
stamps=sorted(t for t,k in changes(samples) if owners[k].endswith(', WindowServer') and k==4294969125)
rc=list(jobs(ev[0]))
used={r[2] for r in high};assert len(used)==len(high)
prev=None
tr=collections.defaultdict(list)
for i,(x,y,h) in enumerate(rc):
 if h!=7:continue
 group=x in used
 if not prev:prev=y;continue
 hits=stamps[bisect.bisect_right(stamps,prev):bisect.bisect_right(stamps,x+50)]
 prev=y
 if len(hits)!=1:continue
 t=hits[0]
 spans=[(min(x,b)-max(t,a),k) for a,b,k in rc[max(0,i-128):i] if t<b and a<x]
 busy=sum(z for z,k in spans)
 v=[x-t,y-x,busy,sum(z for z,k in spans if k==15),sum(z for z,k in spans if k==51),x-t-busy]
 tr[group].append(v)
for k,r in tr.items():
 describe(str(k)+' submit-to-entry,span,busy,15,51,unexplained',r)
 lag=[v for v in r if v[0]>1000]
 describe('lag',lag)
 print('over half by 15 or 51',*[sum(v[h]>.5*v[0] for v in lag) for h in (3,4)])
print('total/strict',sum(k==7 for x,y,k in rc),len(high))
