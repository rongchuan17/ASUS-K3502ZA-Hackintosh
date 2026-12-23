"""Recompute cadence from raw frames. Incomplete receipts never count as a pass."""
from context import *
def detail(path):
 t=path.stem
 log=path.with_suffix('.log').read_text()
 line=next(l for l in log.splitlines() if l.startswith('CADENCE_V7'))
 m={k:float(v) for k,v in re.findall(r'(\w+)=([-0-9.]+)',line)}
 data=rows(path)
 r=[x for x in data if x['presented_t']>0]
 pairs=list(zip(r,r[1:]))
 def gap(x,y,k):return 1e3*(y[k]-x[k])
 def good(x,y,k):return abs(gap(x,y,k)-1000/60)<=2.2
 def early(x):return x['final_present_at_t']-x['gpu_end_t']>=1/120
 late=[x for x in r if x['host_to_present_ms']>45]
 bad=[(x,y) for x,y in pairs if not good(x,y,'presented_t')]
 ready=[(x,y) for x,y in bad if good(x,y,'final_present_at_t') and early(x) and early(y)]
 double=sum(y['presented_t']<=x['presented_t'] for x,y in pairs)
 cross=sum(min(abs(gap(x,y,'presented_t')-v) for v in (1000/120,25))<=2.2 for x,y in bad)
 check(m['mode']==12 and m['expected_60hz']==1800 and m['max_fps']==120 and m['buffers']==3 and m['max_inflight']==1 and m['sec']==30,'parameters')
 hits=len(pairs)-len(bad)
 check(m['submitted']==len(data) and m['shown']==len(r) and hits==m['hit_2x'] and m['non_pos_intervals']==double,'cadence')
 # v7 reports a second percentile calculated by the analysis library in its JSON.
 lag=[1000*(x['presented_t']-x['host_t']) for x in r]
 rec=dict(tag=t,version=re.search(r'v9mtlinitfix (v[0-9.]+):cadence_probe',log)[1],submitted=len(data),shown=len(r),he=round(100*hits/1799,2),hv=round(100*hits/(len(pairs)-double),2),p50=pct(lag,.5),p99=pct(lag,.99),nonpos=double,bad=len(bad),short_or_long=cross,requests_on_grid=sum(good(x,y,'final_present_at_t') for x,y in bad),early_both=len(ready),inverted=sum(x['gpu_start_t']<x['commit_t'] for x in r),late=len(late),early_late=sum(early(x) for x in late),lead=round(stats.median(1e3*(x['final_present_at_t']-x['host_t']) for x in r),3),complete_receipt=path.with_suffix('.json').exists())
 check(abs(rec['he']-m['hit_expected_pct'])<.011 and abs(rec['hv']-m['hit_valid_pct'])<.011,'scores')
 return rec
if __name__=='__main__':
 refs=[detail(prior/'证据/reference'/(n+'.csv')) for n in ['1A','2C']]
 table(out/'prior-frames.csv',refs)
 for r in refs:print(r)
