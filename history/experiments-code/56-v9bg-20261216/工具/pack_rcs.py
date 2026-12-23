from pathlib import Path
import hashlib,json
r=json.loads(Path('证据/rcs-build.log').read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
b=Path('回滚/v9bg.plist').read_bytes()
c=b.replace(b'V9bg.kext',b'V9bf2Rcs1.kext')
Path('回滚/rcs1.plist').write_bytes(c)
s=Path('工具/efi.py').read_text().replace('V9bg.kext','V9bf2Rcs1.kext').replace('v9bg','rcs1').replace('候选/kernel/','候选/rcs/').replace(sha(b),sha(c)).replace(json.loads(Path('证据/build2.log').read_text())['sha256'],r['sha256'])
s=s.replace("need((w/'证据/full.log')","need((w/'证据/fair.log').read_text().count('ALL v9bf3 offline tests PASSED')==2 and (w/'证据/full.log')")
Path('工具/rcs_efi.py').write_text(s)
s=Path('工具/bootcheck.py').read_text().replace(json.loads(Path('证据/build2.log').read_text())['module_uuid'],r['module_uuid']).replace('v9bg','RCS1')
i=s.index('if not all(');j=s.index("print('RCS1",i)
s=s[:i]+"""if not all(k in d for k in ['xe-bg-service-attempts','xe-bg-service-grants','xe-gpu-reset-diag-count','xe-wake-timeout-count']):sys.exit('missing counters')
if d['xe-gpu-reset-diag-count'] or d['xe-wake-timeout-count']:sys.exit('reset or timeout detected')
"""+s[j:]
Path('工具/rcs_bootcheck.py').write_text(s)
