from pathlib import Path
import hashlib,re,json
e=Path(__file__).resolve().parents[1]/'证据'
for h in ('000218','013021','141837'):
 p,=Path('/Library/Logs/DiagnosticReports').glob('Kernel_2026-12-14-'+h+'*.gpuRestart')
 b=p.read_bytes();t=b.decode(errors='replace')
 print('source',p.name,'sha256',hashlib.sha256(b).hexdigest())
 for l in t.splitlines():
  if re.match(r'^(Date/Time:|Application:|Signature:|Event:|RCS Ring is:|BCS Ring is:|VCS0 Ring is:|  Processing hang| +\d+: +0x\w+ +0x\w+.*BUSY)',l):print(l)
 for ring in ('RCS','BCS'):
  print(ring,*t.split('-- '+ring+' Ring --')[1].splitlines()[1:3])
raw=json.loads((e/'post-reset.json').read_text())
print(raw['time'],raw['trace'])
for k,z in raw['gpu'].items():
 if 'timeout' in k and z or k in ['xe-wake-epoch','xe-rec-resets','xe-gpu-reset-diag-count']:print(k,z)
print('last submitted returned',hex(raw['gpu']['xe-wake-last-timeout-submitted']),hex(raw['gpu']['xe-wake-last-timeout-returned']))
