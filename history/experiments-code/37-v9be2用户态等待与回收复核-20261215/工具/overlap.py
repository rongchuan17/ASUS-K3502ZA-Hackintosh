"""Measure reported starts of peer work within queued intervals. No GPU access."""
from build import *
from bisect import bisect_left,bisect_right
import csv,statistics
d=next(r.parent.glob('31-v9be2并发*'))/'证据'
cmds=[];rounds=[]
def quant(x,q):
 return sorted(x)[int(len(x)*q)]
def save(name,rows):
 with (a/name).open('w') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
for mode in ('natural','boost'):
 p=d/(mode+'-timeline')
 for inf in csv.DictReader((p/'results.csv').read_text().splitlines()):
  tag=inf['tag']
  data=json.loads((p/(tag+'.json')).read_text())
  check(data['counters_valid']==data['cb_exact']==1 and data['handoffs']==data['cb_checked'],'counters')
  raw=list(csv.DictReader((p/(tag+'.csv')).read_text().splitlines()))
  valid=[{k:float(v) for k,v in row.items()} for row in raw]
  valid=[z for z in valid if 0<z['start']<=z['gpuBegin']<=z['gpuFinish']<=z['completed'] and z['start']<=z['returned']<=z['completed']]
  n=int(data['bg_queues'])
  where=dict(mode=mode,tag=tag,version=data['driver'],queues=n,depth=int(data['depth']))
  qs={int(i['queue']) for i in valid}
  check(len(qs)==n and len(raw)==2880,'queues')
  for q in qs:
   seq=sorted([z for z in valid if z['queue']==q],key=lambda z:z['idx'])
   check(all(x['idx']<y['idx'] and x['start']<=y['start'] for x,y in zip(seq,seq[1:])),'index order')
  begins={q:sorted(x['gpuBegin'] for x in valid if x['queue']==q) for q in qs}
  waits=[];same=[];other=[];later=[];slow=[]
  for x in valid:
   lo=x['returned']; hi=x['gpuBegin'];queue=int(x['queue'])
   waits.append(max(0,hi-lo))
   m={q:max(0,bisect_left(ts,hi)-bisect_right(ts,lo)) for q,ts in begins.items()}
   same.append(m[queue]);other.append(sum(m.values())-m[queue])
   if hi-lo>=8.3333333333:
    # Include only commands whose CPU submit started AFTER this one's return.
    passed=[z for z in valid if z['start']>lo and z['gpuBegin']<hi]
    k=sum(z['queue']!=queue for z in passed)
    margin=sum(z['queue']!=queue and z['start']>lo+1 and z['gpuBegin']<hi-1 for z in passed)
    older=sum(z['queue']==queue and z['idx']<x['idx'] and z['gpuFinish']>lo for z in valid)
    if mode=='natural' and tag=='01A' and x['idx']==1173:
     entries=[x]+sorted(passed,key=lambda t:t['gpuBegin'])
     save('sample-1173.csv',[dict(q=int(z['queue']),idx=int(z['idx']),**{key:round(z[key]-lo,6) for key in ['start','returned','gpuBegin','gpuFinish','completed']},inside=int(z['start']>lo+1 and z['gpuBegin']<hi-1)) for z in entries])
    later.append(k)
    slow.append(dict(**where,q=queue,idx=int(x['idx']),queue_ms=round(hi-lo,5),same_starts=m[queue],peer_starts=other[-1],later_peer=k,later_same=len(passed)-k,margin_peer=margin,older_unfinished=older))
  cmds.extend(slow)
  rounds.append(dict(**where,valid=len(valid),handoffs=int(data['handoffs']),split=int(data['split']),split_tmo=int(data['split_tmo']),pace_tmo=int(data['timeouts']),wait99=round(quant(waits,.99),4),slow=len(slow),no_peer=sum(z['peer_starts']==0 for z in slow),any_later_peer=sum(k>0 for k in later),max_later_peer=max(later,default=0),any_later_same=sum(z['later_same']>0 for z in slow)))
save('backlog-rounds.csv',rounds);save('backlog-slow.csv',cmds)
check(len(rounds)==24 and sum(x['valid'] for x in rounds)==69119,'rounds')
for version in ['v4.17','v4.23']:
 for n in [2,4]:
  b=[z for z in rounds if z['version']==version and z['queues']==n]
  print(version,n,*[sum(z[k] for z in b) for k in ['valid','handoffs','split','split_tmo','pace_tmo','slow','no_peer','any_later_peer','any_later_same']],max(z['max_later_peer'] for z in b))

rows=[]
for version in ['v4.17','v4.23']:
 for n in [2,4]:
  b=[z for z in cmds if z['version']==version and z['queues']==n]
  head=[z for z in b if not z['older_unfinished'] and not z['same_starts']]
  sub=[z for z in head if z['margin_peer']]
  rows.append(dict(version=version,queues=n,slow=len(b),head=len(head),head_margin=len(sub),rounds=len(set((z['mode'],z['tag']) for z in sub)),max_margin=max([z['margin_peer'] for z in sub],default=0)))
save('backlog-summary.csv',rows)
