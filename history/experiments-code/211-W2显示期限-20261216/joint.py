from unpack import *
from display import *
from model import audit
ds=[decode(p.read_bytes()) for p in sorted(Path(sys.argv[1]).glob('[0-9]*.bin'))]
if len(ds)>1 and ds[1]['phase']['snapshot_ns']-ds[0]['phase']['snapshot_ns']>3000000000:ds=ds[1:]
assert ds and all(not x['rare']['faultCount'] for x in ds)
def merge(sets):
 d={}
 for rows in sets:
  for r in rows:assert d.setdefault(r[0],r)==r
 assert len(d)==max(d)-min(d)+1
 return [d[k] for k in sorted(d)]
def union(sets):return sorted(map(list,set(tuple(v) for rows in sets for v in rows)))
for a,b in zip(ds,ds[1:]):
 assert b['phase']['count']-a['phase']['count']<1024
 assert not b['rare']['faultCount']
d=dict(issues=[],phase={'events':union(s['phase']['events'] for s in ds)},rare={'faultCount':0,'matches':union(s['rare']['matches'] for s in ds)},q6={'rows':merge(s['q6']['rows'] for s in ds)},q7={k:{'rows':merge(s['q7'][k]['rows'] for s in ds)} for k in ('push','display')},q8=merge(s['q8'] for s in ds))
if __name__=='__main__':
 j=extract(d);print([(k,len(v)) for k,v in j.items()])
 rows=display(d);print('display',len(rows))
 for flag in [True,False]:
  for lo,hi in [(0,4500),(4500,8333),(0,8333)]:
   r=[v for v in rows if bool(v[4])==flag and lo<=v[2]<hi]
   if r:print(flag,lo,hi,len(r),sum(v[1]>12500 for v in r),*[median(x) for x in list(zip(*r))[1:]])
 audit(d)
