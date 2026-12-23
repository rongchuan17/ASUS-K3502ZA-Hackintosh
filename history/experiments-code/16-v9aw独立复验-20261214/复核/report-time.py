from pathlib import Path
from datetime import datetime
import hashlib,re
def fmt(d):return datetime.fromtimestamp(d).astimezone().isoformat()
for p in sorted(Path('/Library/Logs/DiagnosticReports').glob("Kernel_2026-12-1[34]-*.gpuRestart")):
 s=p.stat()
 print(p.name.split('_')[1],'birth',fmt(s.st_birthtime),'mtime',fmt(s.st_mtime),'ctime',fmt(s.st_ctime),'size',s.st_size)
 try:
  b=p.read_bytes()
  print('sha256',hashlib.sha256(b).hexdigest())
  for x in b.decode(errors='ignore').splitlines()[:120]:
   if re.search(r'^\s*(Date/Time|Time Awake|Time Since Wake|Signature|OS Version|GPU Restart|System uptime)',x,re.I): print(x[:128])
   elif re.search(r'"timestamp"|^Time:|^Date:',x):print(re.findall(r'20\d\d-\d\d-\d\d[ T][\d:.]+',x)[:2])
 except OSError as exc:print(type(exc))
