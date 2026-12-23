"""Compare matched IORegistry clients. Counters are not elapsed wall time or per-engine submission counts."""
from lib import *
from collections import Counter
out=[];seconds=[]
def analyze(label,path,lo=0,hi=float('inf')):
 a=[x for x in readmeter.read(path) if lo<=x['wall']<=hi]
 m=readmeter.report(a)
 check(m['health'] and len(a)>=28,'sample')
 total=Counter();joined=left=invalid=0
 for x,y in zip(a,a[1:]):
  dt=y['t']-x['t'];u=x['clients'];v=y['clients'];q=Counter()
  joined+=len(v.keys()-u.keys());left+=len(u.keys()-v.keys())
  for k in v.keys() & u.keys():
   kind,sub,c=v[k];old,prev,b=u[k]
   if kind!=old or c<b or sub<prev:
    invalid+=1;continue
   q[kind]+=c-b
  total.update(q)
  seconds.append(dict(case=label,wall=x['wall'],dt=round(dt,4),rcs=y['perf-rb-submits-rcs']-x['perf-rb-submits-rcs'],bcs=y['perf-rb-submits-bcs']-x['perf-rb-submits-bcs'],ws=q['WindowServer'],codex=q['Codex'],worker=q['bg_load_worker'],others=sum(q.values())-q['WindowServer']-q['Codex']-q['bg_load_worker']))
 dt=a[-1]['t']-a[0]['t']
 ws,co,bg=(total[k] for k in ('WindowServer','Codex','bg_load_worker'))
 other=sum(total.values())-ws-co-bg
 r=dict(case=label,seconds=m['seconds'],rcs=m['rcs'],bcs=m['bcs'],pkg=m['pkg'],gt=m['gt'],ia=m['ia'],peak=m['temp'][2],idle=m['idle_min'],codex=round(co/dt/1e6,2),ws=round(ws/dt/1e6,2),bg=round(bg/dt/1e6,2),other=round(other/dt/1e6,2),ws_pair_pct=round(100*ws/(ws+co),2) if ws+co else None,added=joined,removed=left,rejected=invalid,ws_active=m['ws'],codex_active=m['codex'],source=str(path.relative_to(h.parents[1])))
 out.append(r)
for name,d in (('bc',e/'bc-daily'),('be2-start',w/'daily'),('be2-settled',j/'settled'),('be2-cool1',j/'cooldown-1'),('be2-cool2',j/'cooldown-2')):
 analyze(name,d/'meter.jsonl')
 s=load(d/'summary.json')
 check(all(out[-1][k]==s[k] for k in ('rcs','bcs','pkg','gt','ia')),'rates')
 print(name,s['front'],set((x.get('width'),x.get('height')) for x in s['window']))
for name,d in (('bc-other',e/'bc-wide'),('be2-chat',w/'be2-native'),('be2-other',j/'matched/be2-other')):
 for r in load(d/'series.json'):
  t=r['tag'];q=load(d/(t+'.json'))
  analyze(name+'-'+t,d/(t+'.jsonl'),q['probe_wall_start'],q['probe_wall_end'])
  check(out[-1]['rcs']==r['measurement']['rcs'],'rcs')
table(j/'clients.csv',out)
table(j/'clients-intervals.csv',seconds)
print(len(out),'rounds',len(seconds),'intervals')
