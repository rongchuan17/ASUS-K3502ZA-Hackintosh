from pathlib import Path
import statistics as st, struct, json, re, math
def percentile(xs,q):return sorted(xs)[math.ceil(len(xs)*q)-1]
for ids in [(81,),(84,),(85,),(84,85)]:
 rows=[]
 for i in ids:
  root=next(Path('..').glob(str(i)+'-*'))
  for n in ('4C','5C','6C','7C'):
   if not (root/(n+'-after.json')).exists():continue
   l=(root/(n+'-dual.log')).read_text()
   assert 'errors=0 wrong=0' in l
   x=list(struct.iter_unpack('<9Q',(root/(n+'-dual.bin')).read_bytes()[20:]))
   assert len(x)==1600
   start=int(re.search('STAGE 401 (.+)',l)[1])
   span=(max(z[-1] for z in x)-start)/1e9
   t=int(re.search('STAGE 201 (.+)',l)[1])/1e9
   y=[float(r.split()[5]) for r in (root/(n+'.txt')).read_text().splitlines()]
   y=[p for p in y if t-.05<=p<=t+.2]
   a,b=[json.loads((root/(n+'-'+tag+'.json')).read_text())['counters'] for tag in ('before','after')]
   for k in ['rcs-q-no-progress','csb-invalid-bank-guards','bcs5-count','wake-timeout-count','rec-resets','ctx1-init-invalid','ctx1-slot-invalid']:assert b[k]==0
   d=lambda k:b[k]-a[k]
   times=[(z[-1]-z[0])/1e6 for z in x]
   rows.append([span,max(v-u for u,v in zip(y,y[1:]))*1e3,percentile(times,.5),percentile(times,.99),d('perf-rb-submits-bcs'),d('ctx1-slot-flush-ns')/1e6])
 if rows:print(ids,len(rows),'aggregate pairs/sec',round(len(rows)*1600/sum(r[0] for r in rows),1),'medians span, gap, pair50, pair99, bcs, slot',*[round(st.median(v),3) for v in zip(*rows)])
