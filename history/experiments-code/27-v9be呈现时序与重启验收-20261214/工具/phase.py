"""Classify anomalies from actual monotonic per-frame measurements, retaining zero intervals."""
from lib import *
import bisect
def classify(d,tag,kernel):
 fr=rows(d/(tag+'.csv'));visible=[x for x in fr if x['presented_t']>0]
 wkpath=d/(tag+'.worker.csv')
 wk=rows(wkpath) if wkpath.exists() else []
 slow=sorted((r['submit_mach_s'],r['done_mach_s']) for r in wk if r['dur_ms']>=10)
 bad=early=late=late_ready=queued=queue_slow=period_ok=phaseflip=flipready=negative=0
 delay45=0;urgent=0;stalled=0;miss=0
 for a,b in zip(visible,visible[1:]):
  dt=(b['presented_t']-a['presented_t'])*1000
  delta=(b['final_present_at_t']-a['final_present_at_t'])*1000
  lag=(b['presented_t']-b['host_t'])*1000
  lead=lambda r:(r['final_present_at_t']-r['gpu_end_t'])*1000
  pos=abs(dt-1000/60)<=2.2
  target=abs(delta-1000/60)<=2.2
  ready=min(lead(a),lead(b))>=1000/120
  busy=any(y>=b['commit_t'] and x<=b['gpu_start_t'] for x,y in slow)
  if lag>45:
   delay45+=1;urgent+=lead(b)<0;stalled+=busy
  if b['pre_gpu_ms']>=10:
   queued+=1;queue_slow+=busy
  if not pos:
   bad+=1;negative+=dt<=0;period_ok+=target
   early+=target and ready
   if abs(dt-1000/120)<=2.2 or abs(dt-25)<=2.2:
    phaseflip+=1;flipready+=target and ready
   miss+=busy
  late+=lead(b)<0
  late_ready+=lead(b)>=1000/120
 return dict(kernel=kernel,tag=tag,intervals=len(visible)-1,nonpos=negative,bad=bad,scheduled=period_ok,early=early,one_or_three=phaseflip,early_one_or_three=flipready,lateGPU=late,earlyGPU=late_ready,late45=delay45,late45_GPUpast=urgent,late45_slow=stalled,queued10=queued,queued10_slow=queue_slow,miss_slow=miss,worker_slow=len(slow))
if __name__=='__main__':
 sets=[('bc-other',e/'bc-wide'),('be2-chat',w/'be2-native'),('be2-other',j/'matched/be2-other')]
 recs=[]
 for name,d in sets:
  if not (d/'series.json').exists():continue
  sub=[classify(d,x['tag'],name) for x in load(d/'series.json')]
  print(name,'heavy',{k:sum(x[k] for x in sub[1:]) for k in sub[0] if k not in ('tag','kernel')})
  recs.extend(sub)
 table(j/'phase.csv',recs)
