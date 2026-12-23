"""Offline only. Summarize the minidumps and the three archived log slices."""
import json,re,hashlib,subprocess,csv,statistics
from datetime import datetime,timezone,timedelta
from pathlib import Path
from collections import Counter
d=Path(__file__).resolve().parents[1]/'证据'
dr=Path('/Library/Logs/DiagnosticReports')
def need(ok):
 if not ok:raise ValueError('evidence mismatch')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(n):return json.loads((d/n).read_text())
def ts(s):return datetime.fromtimestamp(float(s),timezone(timedelta(hours=8))).isoformat(timespec='milliseconds')[11:23]
before=read('postfault.json')
after=read('reboot.json')
o=before['observed']
boot=before['current']['boot_session']
need(after['current']['boot_session']!=boot and before['current']['loaded_uuid']==after['current']['loaded_uuid'])
ev={}
ips=[]
for p in sorted(dr.glob('WindowServer-2026-12-15-080[45]*.ips')):
 x=json.loads(p.read_text().split('\n',1)[1])
 need(x['bootSessionUUID']==boot and x['termination']['namespace']=='WATCHDOG')
 ips.append(dict(sha256=sha(p),time=x['captureTime'],pid=x['pid'],details=x['termination']['details'],thermal=x['thermalPressureLevel']))
need(len(ips)==2)
bin=Path('/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')
uid=subprocess.check_output(['/usr/bin/dwarfdump','--uuid',bin],text=True).split()[1]
spins=[]
for p in sorted(dr.glob('WindowServer_2026-12-15-0805*.spin')):
 t=p.read_text(errors='replace')
 need(any('AppleIntelTGLGraphics ' in s and uid in s for s in t.splitlines()))
 main=re.search(r'^  Thread [^\n]*ws_main_thread.*?(?=^  Thread )',t,re.M|re.S)[0]
 who=re.search(r'blocked by turnstile .*?waiting for kernel_task \[0\] thread (0x\w+)',main)[1]
 owner=re.search('^  Thread '+who+' +.*?(?=^  Thread )',t,re.M|re.S)[0]
 need('IOServiceTerminateThread' in owner and 'IOAcceleratorFamily2' in main and '1-12' in main.splitlines()[-2])
 entries=re.findall(r'\*(\d+) .*?\(AppleIntelTGLGraphics \+ (\d+)\).*?\] +([\d-]+)',owner)
 need(len(entries)>=4)
 names=subprocess.check_output(['/usr/bin/atos','-arch','x86_64','-o',bin,'-l','0x100000000']+[hex(0x100000000+int(i)) for _,i,_ in entries],text=True).splitlines()
 frames=[dict(samples=int(n),span=span,method=name.split(' (in ')[0]) for (n,_,span),name in zip(entries,names)]
 need('commandQueueStop' in names[0] and 'finishEvent' in names[1] and any('checkForProgress' in n for n in names))
 blocked='waiting for kernel_task [0] thread '+who
 procs=re.split('^Process: +',t,flags=re.M)
 waits=sum(blocked in s and s.splitlines()[0].startswith('ioreg [') for s in procs if s)
 spins.append(dict(sha256=sha(p),times=t.splitlines()[:2],main=main.splitlines()[0].strip(),owner=owner.splitlines()[0].strip(),tid=who,waiting_stack_lines=t.count(blocked),ioreg_waiting=waits,frames=frames))
need(len(spins)==2 and spins[0]['tid']==spins[1]['tid']=='0x6f')
ev.update(watchdog=ips,spin=spins,graphics_uuid=uid,graphics_sha256=sha(bin))
logs=sorted(set(s for n in ['fault-events','followup','reboot-events'] for s in (d/(n+'.log')).read_text().splitlines()))
rows=[]
for s in logs:
 event=re.search(r'GPURestart\w+|checkGPUProgress',s)
 ch=re.search(r'(?:stampIdx=|channel )(\d+)',s)
 tid=re.search(r'kernel\[0:(\w+)\]',s)
 if not (event and tid and ch):continue
 rows.append((s[11:23],event[0],int(ch[1]),'0x'+tid[1],'/'.join(re.findall(r'waitingOnIdx=(\d+)',s))))
with (d/'events.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['time','event','channel','thread','waitingOnIdx']);w.writerows(rows)
skips=[r for r in rows if r[1]=='GPURestartSkipped' and r[2]==28]
held=[r for r in skips if r[3]=='0x6f']
sec=lambda s:datetime.fromisoformat('2026-12-15T'+s+'+08:00').timestamp()
ev['events']=dict(counts=dict(Counter(r[1]+'-'+str(r[2]) for r in rows)),first_skip=skips[0],last_skip=skips[-1],terminate_skips=len(held),first_on_terminate=held[0],median_skip_interval_s=round(statistics.median(sec(b[0])-sec(a[0]) for a,b in zip(skips,skips[1:])),3))
p,=dr.glob('Kernel_2026-12-15-080221*.gpuRestart')
gpu=p.read_text()
match=re.search(r'(?m)^\s*28:\s+(0x\w+)\s+(0x\w+)',gpu)
pair=[int(s,16) for s in match.groups()]
need(pair==[o['xe-wake-last-timeout-'+s] for s in ['submitted','returned']] and o['xe-wake-last-timeout-idx']==28)
ev['gpu']=dict(sha256=sha(p),summary=[s.strip() for s in gpu.splitlines() if re.match(r'^(Application:|Signature:|Processing hang for|RCS Ring is:|CCS Ring is:|Event:)',s)],channel28=pair,postfault_gap=pair[0]-pair[1])
a=[json.loads(s) for s in (d/'recovery.jsonl').read_text().splitlines()]
keys=['perf-rb-submits-rcs','perf-rb-submits-ccs','wake-timeout-count','rec-resets','gpu-reset-diag-count']
points=[dict(at=ts(r['wall']),temp=r['temp'],**{k:r[k] for k in keys}) for r in a[20:]]
points.append(dict(at=ts(before['when']),temp=before['thermal']['temp'],**{k:o['xe-'+k] for k in keys}))
end=max(float(r['done_wall_s']) for r in csv.DictReader((d/'reference/6C.worker.csv').open()))
ev.update(probe_end=ts(read('reference/6C.json')['metrics']['probe_wall_end']),worker_end=ts(end),last_precheck=read('reference/final.json')['read_at'],to_first_progress_alarm_s=round(sec(next(r[0] for r in rows if r[1]=='checkGPUProgress'))-end,3),points=points)
ev['boots']=[dict(id=r['current']['boot_session'],start=ts(r['current']['boot_sec']),sample=ts(r['when']),status=r['current']['runtime_status'],uuid=r['current']['loaded_uuid'],hz=r['hz']) for r in (before,after)]
(d/'incident.json').write_text(json.dumps(ev,ensure_ascii=False,indent=2)+'\n')
print(ev['events'],ev['gpu'],ev['to_first_progress_alarm_s'])
for s in spins:print(s['ioreg_waiting'],[(f['samples'],f['method'].split('::')[-1]) for f in s['frames']])
