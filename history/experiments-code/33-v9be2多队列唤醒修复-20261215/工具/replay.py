from compile import *
import statistics as st,csv
def table(name,result):
 with (a/name).open('w') as f:
  w=csv.DictWriter(f,fieldnames=list(result[0]));w.writeheader();w.writerows(result)
def p99(xs):return round(sorted(xs)[int(len(xs)*.99)],4)
events=[];scenarios=[];work=[]
for env in ('natural','boost'):
 folder=base/('证据/'+env+'-timeline')
 for row in csv.DictReader((folder/'results.csv').open()):
  tag=row['tag']; info=json.loads((folder/(tag+'.json')).read_text())
  assert info['tag']==tag and info['driver']==row['driver'] and info['errors']==0 and info['kernel_clean']==1
  rows=[{k:float(v) for k,v in x.items()} for x in csv.DictReader((folder/(tag+'.csv')).open())]
  assert len(rows)==2880 and len(set(x['idx'] for x in rows))==2880
  def meta():return dict(env=env,tag=tag,queues=int(info['bg_queues']),depth=int(info['depth']),version=info['driver'])
  ok=[x for x in rows if x['start']<=x['returned']<=x['completed'] and x['start']<=x['gpuBegin']<=x['gpuFinish']<=x['completed']]
  work.append(dict(**meta(),count=len(ok),excluded=len(rows)-len(ok),commit=p99([x['returned']-x['start'] for x in ok]),pre_gpu=p99([max(0,x['gpuBegin']-x['returned']) for x in ok]),gpu=p99([x['gpuFinish']-x['gpuBegin'] for x in ok]),after_gpu=p99([x['completed']-x['gpuFinish'] for x in ok]),commit_over20=sum(x['returned']-x['start']>20 for x in rows),fg_p99=info['p99_ms'],fg_s=info['fg_s'],bg_s=info['bg_s'],waits=int(info['waits'])))
  for begin in ['start','returned']:
   if not all(x['completed']>x[begin] for x in rows):continue
   order=sorted((x[t],op,int(x['queue']),i) for i,x in enumerate(rows) for t,op in ((begin,1),('completed',0)))
   seq=''.join('%d %d %d\n'%(op,q,i) for _,op,q,i in order)
   for v in [0,1]:
    events.extend([str(v)+'\n',seq]);scenarios.append(dict(**meta(),begin=begin,early=v))
table('stages.csv',work)
for ver in ('423','424'):
 res=fixture(ver,r/'工具/trace.m',instrument=True,data=''.join(events))
 lines=res.splitlines();assert len(lines)==len(scenarios)
 for i,(l,s) in enumerate(zip(lines,scenarios)):
  number,v,peak,broad,local,split=map(int,l.split(','))
  assert i==number and v==s['early'] and split==5760
  if ver=='424':assert peak==s['peak'] and broad+local==2880
  else:assert broad+local==2880*(1+v)
  s.update(peak=peak);s.update({ver+'_all':broad,ver+'_one':local,ver+'_split':split})
table('replay.csv',scenarios)
print(len(work),len(scenarios),'excluded from stage splits',sum(x['excluded'] for x in work))
for nq in (2,4):
 for begin in ('start','returned'):
  for early in (0,1):
   subset=[s for s in scenarios if (s['queues'],s['begin'],s['early'])==(nq,begin,early)]
   print(nq,begin,early,len(subset),*[sum(s[k] for s in subset) for k in ['423_all','423_one','424_all','424_one']])
for e in ('natural','boost'):
 for v in ('v4.17','v4.23'):
  part=[x for x in work if x['env']==e and x['queues']==2 and x['version']==v]
  print(e,v,*[round(st.mean(x[k] for x in part),4) for k in ['commit','pre_gpu','gpu','after_gpu','fg_p99','fg_s','bg_s','waits']],sum(x['commit_over20'] for x in part))
