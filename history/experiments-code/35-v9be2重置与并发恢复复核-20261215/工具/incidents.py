from timing import *
from datetime import datetime,timezone,timedelta
import re
old=next(r.parent.glob("31-v9be2并发*"))/'证据'
hist=next(r.parent.glob('34-v9be2呈现*'))/'证据'
def read(p):return json.loads(p.read_text())
def gettime(d):return datetime.fromtimestamp(d['wall'],timezone(timedelta(hours=8))).strftime('%H:%M:%S.%f')[:-3]
records=[]
for f in sorted(Path('/Library/Logs/DiagnosticReports').glob('Kernel_*.gpuRestart')):
 if f.name[7:24]>'2026-12-15-083718':continue
 s=f.read_text()
 def field(pat):return re.search(pat,s,re.S)[1]
 sig=int(field(r'Signature:\s+(\d+)'))
 stamps={int(i):(int(x,16),int(y,16)) for i,x,y in re.findall(r'(?m)^ *(\d+):\s+(0x\w+)\s+(0x\w+) <- BUSY',s)}
 def group(lo,hi):return [i for i in sorted(stamps) if lo<=i<=hi]
 ccs=group(24,31);bcs=group(32,35)
 ctrl=field(r'-- CCS Ring --.{0,500}?RING_CTRL\s+= (0x\w+)')
 def reg(n):return next(iter(re.findall('GFXREG_RENDERDEBUG_'+n+r'\s+: (0x\w+)',s)),'')
 records.append(dict(time=f.name[7:24],signature=sig,hash=sha(f),hung=' '.join(re.findall(r'(?m)^(\w+) Ring is:.*Appears hung',s)),ccs_ctrl=ctrl,ccs=' '.join(map(str,ccs)),gaps=' '.join(str((stamps[i][0]-stamps[i][1])&0xffffffff) for i in ccs),bcs=' '.join(map(str,bcs)),ipehr=reg('IPEHR'),acthd=reg('ACTHD')))
check(len(records)==19 and len(set(x['hash'] for x in records))==19,'report cohort')
for sig in sorted(set(x['signature'] for x in records)):
 q=[x for x in records if x['signature']==sig]
 print('signature count ccs bcs bcs_report_hung',sig,len(q),sum(bool(x['ccs']) for x in q),sum(bool(x['bcs']) for x in q),sum('BCS' in x['hung'] for x in q))
check(all((x['signature']==803)==bool(x['ccs']) and int(x['ccs_ctrl'],16)==0 for x in records),'distribution')
check([x['hash'] for x in records[-2:]]==[x['gpu']['sha256'] for x in read(hist/'incidents.json')['incidents']],'link')
table('reports.csv',records)
before=read(old/'reference/final.json');after=read(old/'postfault.json')
check(before['runtime_details']['boot_session']==after['current']['boot_session']==read(hist/'incidents.json')['incidents'][0]['boot'],'session')
check(after['current']['loaded_uuid']==before['runtime_details']['loaded_uuid']==read(ref/'candidate-build/result.json')['module_uuid'],'module')
t0=datetime.fromisoformat(before['read_at']).timestamp();t1=after['when']
raw=[json.loads(x) for x in (old/'recovery.jsonl').read_text().splitlines()]
check(t0<raw[0]['wall']<raw[-1]['wall']<t1 and len(raw)==41 and all(0<y['t']-x['t']<2 and x['unit']==y['unit']==14 for x,y in zip(raw,raw[1:])),'clock')
def between(b,e):
 x,y=raw[b],raw[e];dt=y['t']-x['t']
 def d(k):return y[k]-x[k]
 def energy(k):return round((d(k)&0xffffffff)/(2**x['unit'])/dt,3)
 return dict(start=gettime(x),end=gettime(y),s=round(dt,4),rcs=d('perf-rb-submits-rcs'),bcs=d('perf-rb-submits-bcs'),ccs=d('perf-rb-submits-ccs'),defer=d('async_defers'),per_s=round(d('async_defers')/dt,1),idle_waits=d('async_hw_waits'),timeout=d('wake-timeout-count'),reset=d('rec-resets'),pkg_w=energy('pkg'),ia_w=energy('ia'),gt_w=energy('gt'),max_t=max(z['temp'] for z in raw[b:e+1]),long_gap=int(any(not .3<q['t']-p['t']<2 for p,q in zip(raw[b:e],raw[b+1:e+1]))))
table('intervals.csv',[between(i,i+1) for i in range(40)])
w=[between(*b) for b in [(0,20),(20,21),(21,24),(24,25),(25,28),(28,29),(29,40)]]
table('periods.csv',w)
for o in w:print(*o.values())
check(all(not any(z[k] for k in ('rcs','bcs','ccs')) for z in w[2:6]),'stalled')
check(w[4]['defer']==23040 and w[4]['idle_waits']==0 and w[5]['reset']==1,'deferred')
initial={**before['ioreg'],**before['queues']};last=after['observed']
keys=['rcs-q-empty-probes','rcs-q-nonempty-calls','rcs-q-multi-record','rcs-q-no-progress','rcs-q-past-tail','bcs-defer-only','perf-rb-submits-rcs','perf-rb-submits-ccs','perf-rb-submits-bcs']
q=[dict(key=k,before=initial['xe-'+k],after=last['xe-'+k],delta=last['xe-'+k]-initial['xe-'+k]) for k in keys]
table('counters.csv',q)
print('elapsed/empty per second/per nonempty',t1-t0,q[0]['delta']/(t1-t0),q[0]['delta']/q[1]['delta'])
print('lower bound on RCS deferrals in three seconds if 32-bit BCS counter has not wrapped: ',w[4]['defer']-q[5]['delta'])
print('source hashes')
for p in [old/'recovery.jsonl',old/'reference/final.json',old/'postfault.json',hist/'incidents.json',hist/'module.txt',hist/'boot.txt']:print(sha(p),p.relative_to(r.parent))
