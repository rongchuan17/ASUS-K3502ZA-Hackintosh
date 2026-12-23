import json,statistics as st,collections,struct,re
from pathlib import Path
n='6C'
d=json.load(open(n+'-after.json'))
q=d['phase']['events']
raw=list(struct.iter_unpack('<13Q',Path(n+'-dual.bin').read_bytes()[20:]))
lo=min(x[0] for x in raw)/1e3;hi=max(x[8] for x in raw)/1e3
log=Path(n+'-dual.log').read_text()
start,stop=[int(re.search('STAGE '+str(i)+' (.+)',log)[1])/1000 for i in (38,40)]
rows=[list(map(float,l.split())) for l in open(n+'.txt')]
ts=list(dict.fromkeys(round(r[5]*1e6) for r in rows if r[5]>0))
assert q[0][0]<ts[0] and ts[-1]<q[-1][0]
acc=collections.defaultdict(list)
for a,b in zip(ts,ts[1:]):
 seg='init' if start<=a<stop else 'steady' if lo<=a<hi else 'other'
 preceding=[v for v in q if v[3]=='rcs' and a-8333<=v[0]<a and v[4] and not v[5]]
 peak=max([v[1] for v in preceding],default=0)
 acc[seg,b-a>12500].append((b-a,peak))
for k,v in sorted(acc.items()):
 print(k,len(v),'prior RCS >=2ms entries',sum(z>0 for x,z in v),'over4ms',sum(z>4000 for x,z in v),'median peak us',st.median(z for x,z in v))
