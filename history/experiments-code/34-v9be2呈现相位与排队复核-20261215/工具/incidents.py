"""Read archived logs and dated crash reports only. No live GPU calls."""
import re,json,hashlib,subprocess as sp
from collections import Counter
from replay import a,r,root,check,table
dr=__import__('pathlib').Path('/Library/Logs/DiagnosticReports')
b=next(root.glob('31-v9be2并发*'))/'证据'
bin=__import__('pathlib').Path('/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')
uid=sp.check_output(['/usr/bin/dwarfdump','--uuid',bin],text=True).split()[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def lines(name,lo,hi):
 return sorted(set(l for l in name.read_text().splitlines() if l.startswith('2026-12-15 ') and lo<=l[11:23]<hi))
def time(s):return s[11:23]
def thread(s):return '0x'+re.search(r'kernel\[0:(\w+)\]',s)[1]
def spins(pattern):
 out=[]
 for p in sorted(dr.glob(pattern)):
  t=p.read_text()
  check(any('AppleIntelTGLGraphics ' in s and uid in s for s in t.splitlines()),'UUID')
  main=re.search(r'^  Thread [^\n]*ws_main_thread.*?(?=^  Thread )',t,re.M|re.S)[0]
  waits='waiting for kernel_task [0] thread 0x6f'
  check(waits in main and '1-12' in main.splitlines()[-2],'wait')
  own=re.search(r'^  Thread 0x6f +.*?(?=^  Thread )',t,re.M|re.S)[0]
  check('IOServiceTerminateThread' in own,'owner')
  frames=re.findall(r'\*(\d+) .*?\(AppleIntelTGLGraphics \+ (\d+)\)',own)
  names=sp.check_output(['/usr/bin/atos','-arch','x86_64','-o',bin,'-l','0x100000000']+[hex(0x100000000+int(i)) for _,i in frames],text=True).splitlines()
  check('commandQueueStop' in names[0] and 'finishEvent' in names[1] and any('checkForProgress' in n for n in names),'path')
  procs=re.split('^Process: +',t,flags=re.M)
  out.append(dict(sha256=sha(p),time=t.splitlines()[:2],main=main.splitlines()[0].strip(),owner=own.splitlines()[0].strip(),ioreg=sum(waits in z and z.startswith('ioreg [') for z in procs),functions=[(int(n),f.split(' (in ')[0]) for (n,_),f in zip(frames,names)]))
 check(len(out)==2,'samples');return out
def capture(tag,lo,hi,ipsp,spinp,idx,origin):
 sid=json.loads((b/origin).read_text())['current']['boot_session']
 ips=[]
 for p in sorted(dr.glob(ipsp)):
  x=json.loads(p.read_text().split('\n',1)[1])
  check(x['bootSessionUUID']==sid and x['termination']['namespace']=='WATCHDOG','boot')
  ips.append(dict(sha256=sha(p),time=x['captureTime'],reason=x['termination']['details'],thermal=x['thermalPressureLevel']))
 check(len(ips)==2,'watchdog reports')
 p,=dr.glob('Kernel_2026-12-15-'+tag+'*.gpuRestart')
 t=p.read_text()
 busy={int(i):(int(x,16),int(y,16)) for i,x,y in re.findall(r'(?m)^ *(\d+):\s+(0x\w+)\s+(0x\w+) <- BUSY',t) if int(i)<60}
 regs={k:re.search('GFXREG_RENDERDEBUG_'+k+r' +: (0x\w+)',t)[1] for k in ('ACTHD','IPEHR')}
 h,tai=[int(x,16) for x in re.findall(r'RING_(?:HEAD|TAIL) .*?offset = (0x\w+)',t)[:2]]
 gpu=dict(sha256=sha(p),application=re.search('Application: +(.+)',t)[1],sig=int(re.search('Signature: +(\\d+)',t)[1]),ring_delta=tai-h,rcs=regs,busy=busy)
 raw=lines(a/'first-waits.log' if idx==28 else a/'watchdog.log',lo,hi)
 rest=lines(next(root.glob('32-v9be2共享域*'))/'证据/recovery.log' if idx==28 else a/'second.log',lo,hi)
 ns=[s for s in rest if 'no channel associated with stamp_idx '+str(idx)+' ' in s]
 skips=[s for s in rest if 'GPURestartSkipped stampIdx='+str(idx)+' ' in s]
 def ms(s):
  h,m,sec=time(s).split(':');return (int(h)*60+int(m))*60000+int(sec.replace('.',''))
 offsets=[ms(y)-ms(x) for x,y in zip(skips,ns)]
 check(len(ns)==len(skips)==40 and all(thread(x)==thread(y) and 0<=ms(y)-ms(x)<=1 for x,y in zip(skips,ns)),'pairs')
 stamps=[]; earlier=[]
 for s in raw:
  m=re.search(r' stamp (\d+) \(gpu_stamp=(\d+)\)',s)
  if not m:continue
  pair=tuple(map(int,m.groups()))
  if thread(s)=='0x6f':
   check(pair==busy[idx],'stamp match')
   stamps.append(s)
  else:earlier.append((time(s),pair))
 pop=[s for s in raw if 'kernel[0:6f]' in s and ('GPURestartDequeued stampIdx=%d '%idx) in s and s.endswith('waitingOnIdx='+str(idx))]
 check(len(pop)==len(stamps)>1,'dequeue count')
 pairs=[]
 for i,(w,x) in enumerate(zip(stamps,pop)):
  stop=time(stamps[i+1]) if i+1<len(stamps) else hi
  records=[time(s) for s in skips if thread(s)=='0x6f' and time(x)<time(s)<stop]
  check(time(w)<time(x)<stop and len(records)<=1,'order')
  pairs.append(dict(tag=tag,index=idx,wait=time(w),requested=busy[idx][0],gpu_stamp=busy[idx][1],dequeue=time(x),skipped=records[0] if records else 'unobserved'))
 return dict(boot=sid,gpu=gpu,watchdog=ips,stacks=spins(spinp),first_skip=time(skips[0]),last_skip=time(skips[-1]),prior_waits=earlier,skips=len(skips),offset_ms_counts=dict(Counter(offsets)),waits=len(pairs),last_unobserved=sum(p['skipped']=='unobserved' for p in pairs)),pairs
summary=[];seq=[]
for args in [('080221','08:01:20','08:06:38','WindowServer-2026-12-15-080[45]*.ips','WindowServer_2026-12-15-0805*.spin',28,'postfault.json'),('083718','08:36:45','08:41:39','WindowServer-2026-12-15-08[34]*.ips','WindowServer_2026-12-15-08[34]*.spin',27,'reboot.json')]:
 x,y=capture(*args);summary.append(x);seq.extend(y)
 print(args[0],x['gpu'],x['waits'],x['last_unobserved'],x['prior_waits'][:4])
table('wait-chain.csv',seq)
(a/'incidents.json').write_text(json.dumps(dict(driver=uid,current_boot=(a/'boot.txt').read_text(),incidents=summary),indent=2)+'\n')
