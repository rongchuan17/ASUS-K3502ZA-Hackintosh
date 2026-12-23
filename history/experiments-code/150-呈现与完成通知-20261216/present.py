from bisect import bisect_left,bisect_right
import json,glob,statistics as st,collections
from pathlib import Path
boot=json.load(open('boot.json'))
data=[]
for path in sorted(glob.glob('../14[4-7]-*/*.panel')+glob.glob('*.panel')):
 p=Path(path)
 if not p.stat().st_size:continue
 name=p.stem
 d=json.load(open(p.with_name(name+'-after.json')))
 assert d['session']==boot['session'] and not d['issues'] and not d['rare']['faultCount']
 frames=[list(map(float,l.split())) for l in p.read_text().splitlines()]
 assert all(r[6]==4 and r[10]>0 for r in frames)
 q=d['phase'];extra={(t,e):v for t,e,v,c in d['rare']['matches']}
 spans=[(t-extra.get((t,e),age),t,e) for t,age,c,e,ok,changed in q['events'] if ok and not changed]
 ends=[y for x,y,e in spans]
 assert ends==sorted(ends)
 longest=max([y-x for x,y,e in spans]+[0])
 part=[]
 for a,b in zip(frames,frames[1:]):
  if not 0<a[5]<b[5]:continue
  t=round(a[5]*1e6);long=b[5]-a[5]>.0125
  if not q['events'][0][0]+100000<t<q['snapshot_ns']//1000-100000:continue
  near=spans[bisect_left(ends,t-33332):bisect_right(ends,t+41665+longest)]
  flags=[]
  for lag in (-33332,-16666,-8333,0,8333,16666,33332):
   now=t+lag
   for kind in ('rcs','ccs','bcs'):
    flags.append(any(e==kind and min(y,now+8333)-max(x,now)>=3000 for x,y,e in near))
  part.append((path,long,(a[5]-b[10])*1000,flags))
 print(p.parent.name[:3],name,len(part),sum(r[1] for r in part),sum(r[1] and r[2]<=0 for r in part))
 data.extend(part)
for label,s in [('previous',[r for r in data if r[0].startswith('..')]),('new',[r for r in data if not r[0].startswith('..')])]:
 print(label)
 for y in (False,True):
  v=[r[2] for r in s if r[1]==y];print(y,len(v),min(v),st.median(v),sum(k>0 for k in v))
 for i in range(21):
  a,b,c,d=[sum(r[1]==y and r[3][i]==z for r in s) for z in (True,False) for y in (True,False)]
  if a+b<5:continue
  print((-33332,-16666,-8333,0,8333,16666,33332)[i//3],('rcs','ccs','bcs')[i%3],a,a+b,round(a/(a+b),3),c,c+d,round(c/(c+d),3))
