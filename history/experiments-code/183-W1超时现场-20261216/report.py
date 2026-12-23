import re,hashlib
from pathlib import Path
f,=Path('/Library/Logs/DiagnosticReports').glob('Kernel_2026-12-16-204722*.gpuRestart')
raw=f.read_bytes()
s=raw.decode(errors='replace')
stamps={int(i):(int(a,16),int(b,16)) for i,a,b in re.findall(r'^\s*(\d+):\s+(0x\w+)\s+(0x\w+)',s,re.M)}
print(hashlib.sha256(raw).hexdigest(),re.search(r'Application:\s+(\S+)',s)[1],re.search(r'hardware context ID\[(\d+)\]',s)[1],{k:v for k,v in stamps.items() if k<36 and v[0]!=v[1]})
