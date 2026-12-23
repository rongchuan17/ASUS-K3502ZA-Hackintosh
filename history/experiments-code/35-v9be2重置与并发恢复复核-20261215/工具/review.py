from timing import *
from stall import Stall,engines
from datetime import datetime,timedelta,timezone
import importlib.util
def now(row):return datetime.fromtimestamp(row['wall'],timezone(timedelta(hours=8))).strftime('%H:%M:%S.%f')[:-3]
f=next(r.parent.glob('31-v9be2*/工具/recovery_guard.py'))
spec=importlib.util.spec_from_file_location('legacy',f)
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
keys={'wall','t','unit','gt',*engines,'wake-timeout-count','rec-resets','gpu-reset-diag-count','rec-801-seen'}
seen=set();results=[];uniq=set()
for n in range(26,32):
 for p in sorted(next(r.parent.glob(str(n)+'-v9be*')).glob('证据/**/*.jsonl')):
  lines=p.read_text().splitlines()
  if not lines or not keys.issubset(json.loads(lines[0])):continue
  h=sha(p)
  if h in seen:continue
  seen.add(h);obs=Stall(h);prev=None;first=warning='';alerts=invalid=available=0;err=''
  for line in lines:
   z=json.loads(line)
   why=old.reason(z,prev)
   if why and not first:first=now(z);err=why
   val=obs.feed(h,z)
   if val=='invalid_interval':invalid+=1
   if val=='stop_probe_no_progress':
    alerts+=1
    if not warning:warning=now(z)
   if prev and val!='invalid_interval':
    uniq.add((prev['wall'],z['wall'],prev['t'],z['t']));available+=1
   prev=z
  results.append(dict(file=str(p.relative_to(r.parent)),sha256=h,samples=len(lines),valid_intervals=available,bad_interval=invalid,guard_time=first,guard_reason=err,warning=warning,alerts=alerts))
table('stall-replay.csv',results)
print('files samples valid unique_intervals invalid old_flags new_alerts',len(results),*[sum(z[k] for z in results) for k in ['samples','valid_intervals']],len(uniq),sum(z['bad_interval'] for z in results),sum(bool(z['guard_time']) for z in results),sum(z['alerts'] for z in results))
for row in results:
 if row['alerts']:print(row)
def fake(i,rcs,gt,cycle=0):
 return dict(t=i,wall=100+i,unit=14,gt=(i*gt*16384+cycle)&0xffffffff,**dict(zip(engines,[rcs,0,0])))
for seq,w,answers in [([0,1,1,1,1],4,[3]),([0,1,1,2,2],8,[]),([0,0,0,0,0],8,[]),([0,1,1,1,1],3,[]),([0,1,0,0,0],8,[])]:
 g=Stall('t')
 check([i for i,v in enumerate(seq) if g.feed('t',fake(i,v,w,0xffffffff-2*16384*w))=='stop_probe_no_progress']==answers,'control')
for session,row in [('other',fake(1,1,8)),('t',{}),('t',dict(fake(1,1,8),unit=99)),('t',dict(fake(1,1,8),wall=float('nan')))]:
 try:Stall('t').feed(session,row)
 except ValueError:continue
 raise ValueError('accepted malformed input')
print('PASS controls incl inactive, movement, low power, reset, wrap, cross stream, invalid data')
