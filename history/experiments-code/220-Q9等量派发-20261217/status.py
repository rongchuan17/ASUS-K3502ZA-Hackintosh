import sys,datetime,json,subprocess as sp,re
from pathlib import Path
sys.path.insert(0,str(next(Path('..').glob('221-*/工具'))))
import post_reboot_verify as v
from guard import numbers
def read(*cmd):return sp.check_output(cmd,text=True,timeout=30)
s=read('/usr/sbin/ioreg','-lw0')
nums=numbers(s)
boot=read('/usr/sbin/sysctl','-n','kern.bootsessionuuid').strip()
d=json.loads((v.V25_DIR/'证据/post-reboot-ioreg.json').read_text())
keys=v.HEALTH_ZERO_KEYS+['bcs5-count','bcs5-confirmed','csb-sem-fix-bcs','ctx2-target','perf-rb-submits-rcs','perf-rb-submits-ccs','perf-rb-submits-bcs']
libs={name:v.sha(Path('/Library/GPUBundles')/p)==v.EXPECTED[name+'_sha'] for name,p in [('metal','V9AV1/libv9mtlinitfix.dylib'),('xedrv','AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib'),('hdr','V9AV1/libv9hdr10sync.dylib')]}
print(json.dumps(dict(time=datetime.datetime.now().isoformat(),session=boot,sessionMatches=boot==d['boot_session_uuid'],module=v.EXPECTED['kext_uuid'] in read('/usr/bin/kmutil','showloaded','--list-only'),build=re.findall('"asus-bcs-wake-source-build" = "(.*?)"',s),libs=libs,counters={k:nums.get(k) for k in keys},reports=sum(v.reporttime(p.name)>=datetime.datetime.fromisoformat(d['boot_time']).timestamp() for p in Path('/Library/Logs/DiagnosticReports').glob('*.gpuRestart'))),indent=2))
