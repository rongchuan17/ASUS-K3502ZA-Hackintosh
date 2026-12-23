from bisect import bisect_left,bisect_right
from pathlib import Path
import json,glob,collections,statistics as st
def classify(path):
 p=Path(path)
 d=json.load(open(p.with_name(p.stem+'-after.json')))
 assert not d['issues'] and not d['rare']['faultCount'] and d['session']==boot
 rows=d['q6']['rows']
 times=[x[1] for x in rows]
 if sorted(times)!=times:return []
 extra={(t,e):v for t,e,v,c in d['rare']['matches']}
 busy=[]
 for t,age,c,e,ok,changed in d['phase']['events']:
  if not ok or changed or e!='rcs':continue
  a=t-extra.get((t,e),age)
  if a<times[0]+151 or t>times[-1]:continue
  i=bisect_left(times,a-150);j=bisect_right(times,a+1)
  kind='?'
  if j==i+1 and j==bisect_left(times,t-5) and (age<16383 or (t,e) in extra):
   kind=str(rows[i][2])+'/'+str(rows[i][3])
  busy.append((a,t,kind))
 frames=[list(map(float,l.split())) for l in p.read_text().splitlines()]
 out=[]
 for r,s in zip(frames,frames[1:]):
  t=round(r[5]*1e6)
  if not 0<r[5]<s[5] or not times[0]+50000<t<times[-1]-50000:continue
  kinds=[k for a,b,k in busy if min(b,t+8333)-max(a,t)>=3000]
  out.append((kinds[0] if len(kinds)==1 else 'multi' if kinds else 'none',s[5]-r[5]>.0125))
 return out
boot=json.load(open('boot.json'))['session']
for paths in [sorted(glob.glob('../14[4-7]-*/*.panel')),sorted(glob.glob('*.panel'))]:
 allrows=[]
 for path in paths:
  if not Path(path).stat().st_size:continue
  r=classify(path);allrows.extend(r)
  print(Path(path).stem,len(r),[(k,sum(x==k and y for x,y in r),sum(x==k for x,y in r)) for k in ('0/1','2/12','none')])
 for k,n in collections.Counter(x for x,y in allrows).most_common():
  total=sum(x==k and y for x,y in allrows)
  print('group',k,total,n,round(total/n,3))
