"""Read only. Run after a normal boot. Does not load modules."""
import subprocess as sp,re,hashlib,sys,datetime
from pathlib import Path
def read(*args):return sp.check_output(args,text=True)
print(datetime.datetime.now().isoformat())
session=read('/usr/sbin/sysctl','-n','kern.bootsessionuuid').strip()
print('session',session)
loaded=[r for r in read('/usr/bin/kmutil','showloaded','--list-only').splitlines() if 'NootedGreen' in r]
print(*loaded,sep='\n')
lib=hashlib.sha256(Path('/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib').read_bytes()).hexdigest()
print('v4.30',lib)
p=read('/usr/sbin/ioreg','-l','-w0')
d=dict(re.findall(r'"(xe-[^"]+)" = (\d+)',p))
for k,v in sorted(d.items()):
 if k.startswith(('xe-bg-','xe-ws1-','xe-gpu-reset-','xe-csb3-','xe-bcs-csb2-','xe-rcs-csb1-','xe-rec-','xe-wake-timeout-count','xe-csb-sem-fix-','xe-stranded-')):print(k,v)
if len(loaded)!=1 or 'F153607F-9D87-32A1-B345-CDEFEE46BBAE' not in loaded[0]:
 sys.exit('RCS1 not booted or unexpected module')
if lib!='7ad324a68052e4b9a95c3e530dbdd8e456c26073e1550136f79859a5b5ac7557':sys.exit('library changed')
if not all(k in d for k in ['xe-bg-service-attempts','xe-bg-service-grants','xe-gpu-reset-diag-count','xe-wake-timeout-count']):sys.exit('missing counters')
if d['xe-gpu-reset-diag-count'] or d['xe-wake-timeout-count']:sys.exit('reset or timeout detected')
print('RCS1 runtime identity confirmed. Stability requires separate evaluation.')
