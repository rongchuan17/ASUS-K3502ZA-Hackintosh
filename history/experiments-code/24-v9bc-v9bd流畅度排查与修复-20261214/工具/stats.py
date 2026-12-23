from pathlib import Path
import json,statistics as st,sys,collections
e=Path(__file__).resolve().parents[1]/'证据'
def stats(rows):
 a,b=rows[0],rows[-1];dt=b['t']-a['t'];cpu=[j-i for i,j in zip(a['cpu'],b['cpu'])]
 gpu=collections.Counter();moves=collections.Counter()
 for x,y in zip(rows,rows[1:]):
  for k in set(y['clients'])&set(x['clients']):
   name,acc,sub=y['clients'][k];old=x['clients'][k]
   if acc>old[1]:gpu[name]+=(acc-old[1])/dt/1e6
   if sub>old[2]:moves[name]+=1
 out=dict(sec=round(dt,1),busy=round(100*(1-cpu[2]/sum(cpu)),1),idle_min=round(min(x['idle'] for x in rows),1))
 for k in ('rcs','bcs','ccs','render','blitter','active'):
  name='xe-fw-hold-'+k+'-ms' if k in ('render','blitter') else 'xe-perf-active-ticks' if k=='active' else 'xe-perf-rb-submits-'+k
  out[k]=round((b['xe'][name]-a['xe'][name])/dt,2)
 ts=[x['temps']['TCXC'] for x in rows];out.update(tcxc=[min(ts),st.median(ts),max(ts)],fan=st.median(x['rpm'] for x in rows))
 out.update(qtime_per_s_1e6={k:round(v,3) for k,v in gpu.most_common(6)},changes=dict(moves.most_common(5)))
 top=collections.Counter()
 for r in rows:
  for name,pid,pc in r['top']:top[name]+=pc/len(rows)
 out['ps_mean']={k:round(v,1) for k,v in top.most_common(7)}
 return out
def read(p):return [json.loads(l) for l in p.read_text().splitlines()]
if __name__=='__main__':
 for key in sys.argv[1:]:print(key,stats(read(e/(key+'.jsonl'))))
