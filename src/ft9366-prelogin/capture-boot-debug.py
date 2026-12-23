from pathlib import Path
import subprocess,os
base=Path('/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/ft9366-prelogin-20261121')
args=['/usr/bin/log','show','--start','2026-11-21 15:53:00','--end','2026-11-21 15:54:23','--style','compact','--info','--predicate','processID == 277 OR (process == "launchd" AND eventMessage CONTAINS "ft9366-prelogin-agent")']
p=subprocess.run(args,capture_output=True,timeout=55)
for name,contents in [('boot-agent-debug.log',p.stdout),('boot-agent-debug.err',p.stderr)]:
 dest=base/name;dest.write_bytes(contents);os.chmod(dest,0o600);os.chown(dest,501,20)
print('Boot agent diagnostic saved; exit='+str(p.returncode))
