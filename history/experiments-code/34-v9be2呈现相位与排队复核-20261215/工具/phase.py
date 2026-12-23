"""Compare timing of actual frames without changing the original acceptance."""
from replay import *
import re,json
from collections import Counter,defaultdict
def dirn(n):return next(root.glob(str(n)+'-v9be*'))/'证据'
def files():
 for tag,p in [('bc-other',dirn(26)/'bc-wide'),('be2-chat',next((dirn(26)/'post').glob('*/be2-native'))),('be2-other',dirn(27)/'matched/be2-other')]:
  for file in sorted(p.glob('native-*-r?.csv')):yield tag,file,'native'
 for n in (28,29,30,31):
  for file in sorted((dirn(n)/'reference').glob('?[AC].csv')):
   if file.with_suffix('.json').is_file():yield str(n),file,'lib'
 for tag,path in [('traces',dirn(27)/'traces'),('fixed',dirn(28)/'screen'),('credits',dirn(28)/'credits')]:
  for p in sorted(path.glob('*/frames.csv')):yield tag,p,'ticks'
def run(tag,p,kind):
 tick=kind=='ticks'
 raw=read(p);f=[z for z in raw if z['presented_t']>0]
 log=(p.parent/'probe.log' if tick else p.with_suffix('.log')).read_text()
 text=next(v for v in log.splitlines() if v.startswith('CADENCE_V7'))
 m={k:float(v) for k,v in re.findall(r'(\w+)=([-0-9.]+)',text)}
 check(m['mode']==12 and m['max_fps']==120 and len(f)==m['shown'] and len(raw)==m['submitted'],p)
 P=m['period_ms']*.001
 valid='archived'
 if kind=='lib':
  receipt=json.loads(p.with_suffix('.json').read_text());valid=str(receipt.get('valid','unmarked'))
  check(receipt['metrics']['csv_sha256']==hashlib.sha256(p.read_bytes()).hexdigest(),p)
 if tick:
  ticks={z['seq']:z for z in read(p.with_suffix('.csv.ticks')) if z['submitted']}
  check(len(ticks)==len(raw),p)
  for x in f:
   z=ticks[x['tick_seq']]
   check(abs(z['shown']-x['presented_t'])<=.000001 and abs(z['requested']-x['final_present_at_t'])<=.000001,'tick')
   x['completed']=z['completed']
 def frac(x,k):
  n=(x[k]-x['target_t'])/P
  return abs(n-round(n))
 def ready(x):
  if tick:return 0<x['completed']<=x['final_present_at_t']-P
  return 0<x['commit_t']<=x['gpu_start_t']<=x['gpu_end_t']<=x['final_present_at_t']-P
 c=Counter();c['shown']=len(f);c['within1']=sum(frac(x,'presented_t')*P<=.001 for x in f)
 for x,y in zip(f,f[1:]):
  bad=abs(y['presented_t']-x['presented_t']-1/60)>.0022
  c['all']+=1;c['miss']+=bad
  on=abs(y['final_present_at_t']-x['final_present_at_t']-1/60)<=.0022
  if not on:continue
  c['on']+=1;c['on_miss']+=bad
  if not (ready(x) and ready(y) and y['tick_seq']-x['tick_seq']==2):continue
  c['ready']+=1;c['ready_miss']+=bad
  if tag not in ('fixed','credits') and not (x['pll_origin'] and y['pll_origin']):continue
  edges=[frac(z,'final_present_at_t') for z in [x,y]]
  name='edge' if max(edges)<.125 else 'center' if min(edges)>=.375 else 'mid'
  c[name]+=1;c[name+'_miss']+=bad
 check(c['all']-c['miss']==int(m['hit_2x']),str(p))
 data=dict(tag=tag,run=p.parent.name if tick else p.stem,valid=valid,depth=int(m['max_inflight']),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
 return dict(**data,**{k:c[k] for k in 'shown within1 all miss on on_miss ready ready_miss edge edge_miss center center_miss mid mid_miss'.split()})
rows=[run(*args) for args in files()]
table('phase.csv',rows)
for k in ['bc-other','be2-chat','be2-other','28','29','30','31','traces','fixed','credits','lib-valid','native-all']:
 x=[z for z in rows if z['tag']==k or (k=='lib-valid' and z['valid']=='True') or (k=='native-all' and z['tag'] in ['bc-other','be2-chat','be2-other'])]
 def total(n):return sum(z[n] for z in x)
 print(k,len(x),*[total(key) for key in 'shown within1 miss on_miss ready ready_miss edge edge_miss center center_miss'.split()])
