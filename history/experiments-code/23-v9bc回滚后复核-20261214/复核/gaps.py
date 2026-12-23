import sys
from pathlib import Path
import csv,math
e=Path(__file__).resolve().parents[1]/'证据';r=next((e.parents[1]/'07-增量诊断').glob('20261214-v9bc-重启*'))/sys.argv[1]/'cadence-csv'
r=e/'native/cadence-csv' if sys.argv[1]=='native' else r
for p in sorted(r.glob('native-heavy-r?.csv')):
 def get(q):return [{k:float(v) for k,v in x.items()} for x in csv.DictReader(q.open())]
 a=get(p);w=get(p.with_suffix('.worker.csv'));t=sorted(x['done_mach_s'] for x in w)
 lo=a[0]['commit_t'];hi=a[-1]['commit_t']
 gaps=[(x,y) for x,y in zip(t,t[1:]) if x>=lo and y<=hi and (y-x)>.015]
 s=[x for x in a if x['presented_t']>0]
 dt=[(u['presented_t'],v['presented_t']) for u,v in zip(s,s[1:]) if v['presented_t']>u['presented_t']]
 def hits(pairs):return sum(abs((y-x)*1000-1000/60)<=2.2 for x,y in pairs)
 print(p.name,'gaps>15ms',len(gaps),'sum_ms',round(sum((y-x)*1000 for x,y in gaps),2))
 for x,y in gaps:
  print('offset',round(x-lo,4),'gap_ms',round((y-x)*1000,3),'foreground commits',sum(x<=m['commit_t']<=y for m in a),'bg submits',sum(x<=m['submit_mach_s']<=y for m in w))
 for pad in [0,.05]:
  keep=[(x,y) for x,y in dt if not any(x<end+pad and y>start-pad for start,end in gaps)]
  print('padding ms',pad*1000,'omitted',len(dt)-len(keep),'retained_hits',hits(keep),'retained_valid_pct',round(100*hits(keep)/len(keep),2),'pessimistic_pct_original_denominator',round(100*hits(keep)/1799,2))
