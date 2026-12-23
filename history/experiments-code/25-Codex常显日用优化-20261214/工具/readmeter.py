from pathlib import Path
import json,sys,statistics as st
def read(path):
 return [json.loads(l) for l in Path(path).read_text().splitlines() if l.endswith('}')]
def report(rows):
 a,b=rows[0],rows[-1]
 dt=b['t']-a['t']
 assert dt>0 and all(0.3<y['t']-x['t']<2 for x,y in zip(rows,rows[1:]))
 def delta(k):return b[k]-a[k]
 def activity(client):
  return sum(any(who==client and k in x['clients'] and sub>x['clients'][k][1] for k,(who,sub,t) in y['clients'].items()) for x,y in zip(rows,rows[1:]))
 ts=[x['temp'] for x in rows]
 p={k:round((delta(k)&0xffffffff)/(2**a['unit'])/dt,2) for k in ['pkg','ia','gt']}
 rates={k:round(delta('perf-rb-submits-'+k)/dt,2) for k in ['rcs','bcs','ccs']}
 sched={k:delta(k) for k in ['wait_pri_wins','async_hw_waits','async_defers','rcs_el1_seen','rcs-single-el-blocks','bcs_idlw','ccs_idlw'] if k in a and k in b}
 ok=all(not x[k] for x in rows for k in ['rec-801-seen','rec-resets','gpu-reset-diag-count','wake-timeout-count'])
 return dict(seconds=round(dt,3),first=a['wall'],last=b['wall'],**p,**rates,temp=[min(ts),st.median(ts),max(ts)],meter_pct=round(delta('self_cpu_ms')/dt/10,3),idle_min=round(min(x.get('idle',-1) for x in rows),2),codex=activity('Codex'),ws=activity('WindowServer'),window=[x['window'] for x in rows if 'window' in x],health=ok,sched=sched)
if __name__=='__main__':
 for p in sys.argv[1:]:
  rows=read(p)
  z=report(rows)
  print(p,z)
  for i in range(0,len(rows)-1,10):
   q=report(rows[i:i+11])
   print(i,*[q[k] for k in ['rcs','bcs','pkg','ia','gt','temp','idle_min','codex','ws']])
