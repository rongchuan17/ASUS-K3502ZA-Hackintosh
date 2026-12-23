"""v25 user-mode check. No workload or changes to the deployment or its records."""
from pathlib import Path
import sys,subprocess as sp,datetime as dt,re,hashlib,json
root=Path(__file__).resolve().parents[1]
tools=next(root.glob('221-*/工具'))
if hashlib.sha256((tools/'post_reboot_verify.py').read_bytes()).hexdigest()!='b879b9e7d82e289bc72233d64e3970b5588ead49de33388618dc22f74c28b694':
 raise RuntimeError('v25 reference changed')
sys.path.insert(0,str(tools))
import post_reboot_verify as ref
zero=set(ref.HEALTH_ZERO_KEYS + '''bcs5-expired bcs5-pointer bcs5-moved bcs5-active ctx1-init-invalid ctx1-slot-invalid ctx2-changed csb-sem-fix-abort csb-sem-fix-stagnant-abort csb-sem-fix-invalid rcs-q-no-progress'''.split())
keys=zero|set('''bcs5-count bcs5-stable bcs5-confirmed ctx2-target ctx2-guard csb-sem-fix-bcs csb-sem-fix-on csb-stale-hws rcs-pri-sched-on rcs-single-el-blocks rcs-el1-seen rcs-q-multi-record rcs-q-past-tail async-ccs-on async-ccs-defers bcs-defer-only high-pri-credits perf-rb-submits-rcs perf-rb-submits-ccs perf-rb-submits-bcs wake-epoch wake-5000-count wake-5001-count'''.split())
def read(*args):return sp.check_output(args,timeout=30,text=True,errors='replace')
def inspect(d):
 c=d['counters'];issues=[];notes=[]
 for k in sorted(keys):
  if c.get(k) is None:issues.append('missing '+k)
  elif k in zero and c[k]:issues.append(k+'='+str(c[k]))
 if not c.get('bcs5-count')==c.get('bcs5-stable')==c.get('bcs5-confirmed'):issues.append('unresolved BCS decode')
 elif c.get('bcs5-count'):notes.append('corrected BCS, retirement unverified')
 for k in ('csb-sem-fix-bcs','csb-stale-hws'):
  if c.get(k):notes.append(k)
 if d['noise']:issues.append('diagnostic properties')
 if d['reports'] or d['unparsedReports']:issues.append('GPU report or unknown date')
 for k in 'module wake_source_build ui_timeout_build shutdown_csc metal_sha xedrv_sha hdr_sha bundle metal_signature bundle_signature'.split():
  if k not in d['checks']:issues.append('missing '+k)
 for k,v in d['checks'].items():
  if not v:issues.append(k)
 return issues,notes
def parse(s):
 ns={}
 for k,n in re.findall(r'"xe-([^"]+)" = (\d+)',s):
  if k in keys and ns.setdefault(k,int(n))!=int(n):raise ValueError('inconsistent '+k)
 noise=sorted(set(re.findall(r'"((?:xe-|asus-xe-)(?:(?:q[1-9]|w[12]|slot[123]|gt1)-)[^"]*|asus-ccs-timeout-v2|asus-wait-map-v1|asus-bcs-dispatch-v1)" = ',s)))
 return ns,noise
def measure():
 boot=read('/usr/sbin/sysctl','-n','kern.bootsessionuuid').strip()
 since=int(re.search(r'sec = (\d+)',read('/usr/sbin/sysctl','-n','kern.boottime'))[1])
 args=read('/usr/sbin/sysctl','-n','kern.bootargs').split()
 module=read('/usr/bin/kmutil','showloaded','--list-only','--bundle-identifier','com.StezzaPilot.NootedGreen')
 s=read('/usr/sbin/ioreg','-lw0')
 c,noise=parse(s)
 e=ref.EXPECTED
 checks={'module':e['kext_uuid'] in module}
 for k,key in [('wake_source_build','asus-bcs-wake-source-build'),('ui_timeout_build','asus-ui-timeout-build'),('shutdown_csc','asus-console-output-black')]:
  checks[k]=re.findall('"'+key+'" = "([^"]+)"',s)==[e[k]]
 gpu=Path('/Library/GPUBundles')
 bundle=gpu/'AppleIntelTGLGraphicsMTLDriver.bundle'
 metal=gpu/'V9AV1/libv9mtlinitfix.dylib'
 for k,p in [('metal_sha',metal),('xedrv_sha',bundle/'Contents/MacOS/libxedrv.dylib'),('hdr_sha',gpu/'V9AV1/libv9hdr10sync.dylib')]:
  checks[k]=ref.sha(p)==e[k]
 checks['bundle']=ref.digest(bundle)==e['bundle_digest']
 for label,p in [('metal',metal),('bundle',bundle)]:
  checks[label+'_signature']=sp.run(['/usr/bin/codesign','--verify','--strict','--deep',str(p)],timeout=20).returncode==0
 reports=unknown=0
 for p in Path('/Library/Logs/DiagnosticReports').iterdir():
  if p.name.endswith('.gpuRestart'):
   ts=ref.reporttime(p.name)
   if ts==0:unknown+=1
   elif ts>=since:reports+=1
 d=dict(time=dt.datetime.now().astimezone().isoformat(),boot=boot,since=dt.datetime.fromtimestamp(since).astimezone().isoformat(),checks=checks,counters=c,noise=noise,reports=reports,unparsedReports=unknown,disablegfxpreemption='-disablegfxpreemption' in args)
 d['issues'],d['notes']=inspect(d)
 return d
def snapshot(path):
 d=measure()
 with Path(path).open('x') as f:json.dump(d,f,indent=2,sort_keys=True)
 if d['issues']:raise RuntimeError(d['issues'])
 return d
if __name__=='__main__':
 d=measure();print(json.dumps(d,indent=2,sort_keys=True));sys.exit(2 if d['issues'] else 0)
