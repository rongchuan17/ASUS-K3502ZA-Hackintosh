from cool import *
import guard,struct
original_read=guard.read
def track(d):
 return {k:v for k,v in d['counters'].items() if k.startswith(('csb-','bcs5-')) or 'wait-timeout' in k}
ref=json.load(open('b0-after.json'))
old=track(json.load(open('boot.json')))
assert {k:v for k,v in track(ref).items() if old[k]!=v}=={'csb-sem-fix-n':1,'csb-sem-fix-bcs':1,'csb-stale-hws':1}
for label in ('verify0','verify1'):
 sample0=json.load(open(label+'.json'))
 assert not sample0['issues'] and track(sample0)==track(ref) and sample0['session']==ref['session']
def check(name):
 def read(*args):
  s=original_read(*args)
  if args[0]=='/usr/sbin/ioreg':
   for key,data in re.findall(r'"asus-bcs-(recent-v1|wake-source-v1)" = <([0-9a-fA-F]+)>',s):
    Path(name+'-'+key+'.bin').write_bytes(bytes.fromhex(data))
  return s
 guard.read=read
 try:
  with open(name+'.json','x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q5-slot3-gt1-q6')
 finally:guard.read=original_read
 d=json.load(open(name+'.json'))
 print(name,d['time'],d['issues'],d['observations'],flush=True)
 assert not rc and not d['issues'] and d['session']==ref['session'] and d['q6']['rows'] and not d['rare']['faultCount']
 assert d['observations']==ref['observations'] and track(d)==track(ref)
 assert not any(d['counters']['ctx1-'+k+'-invalid'] for k in ('init','slot'))
 assert not any(d['counters'][k] for k in ('csb-sem-fix-abort','rcs-q-no-progress','slot1-changed'))
