from pathlib import Path
import subprocess,os
base=Path('/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/ft9366-prelogin-20261121')
args=['/usr/bin/log','show','--start','2026-11-21 17:06:00','--end','2026-11-21 17:11:00','--style','compact','--info','--predicate','process == "tccd" AND (eventMessage CONTAINS[c] "ft9366" OR eventMessage CONTAINS[c] "ASUS指")']
p=subprocess.run(args,capture_output=True,timeout=55)
dest=base/'v102-prelogin-tcc.log';dest.write_bytes(p.stdout);os.chmod(dest,0o600);os.chown(dest,501,20)
print('TCC diagnostic exit='+str(p.returncode)+' bytes='+str(len(p.stdout)))
