from pathlib import Path
import json,re,csv,collections,hashlib,math
from fractions import Fraction
o=Path(__file__).resolve().parents[1];e=o/'证据';base=o.parent/'07-增量诊断'
y=next(base.glob('20261214-v9ay-*'));z=next(base.glob('20261214-v9az-*重载*'))
diag=json.loads(next(y.glob('evidence/801*/*.json')).read_text())['diagnostic_reports']
diagout=[]
for r in diag:
 p=Path('/Library/Logs/DiagnosticReports')/r['file']
 raw=p.read_text(errors='replace')
 m=re.search(r'^\s*Signature:\s*(\S+)',raw,re.M)
 sig=m[1] if m else '?'
 def reg(addr):
  a=re.search(r'^\[0x'+addr+r'\].*?:\s*(0x[0-9a-fA-F]+)',raw,re.M|re.I)
  return int(a[1],16) if a else None
 h,t,i,c,b=[reg(addr) for addr in ('2034','2030','2068','2200','20d0')]
 full=None if None in (h,t,i,c) else (h&0x1ffffc)==(t&0x1ffffc) and i==0x03800000 and c==0x10
 diagout.append(dict(time=r['timestamp'],old=r['signature'],sig=sig,head=h,tail=t,ipehr=i,csflfsm=c,reset=b,full=full,policy=True if b==1 else full,sha=hashlib.sha256(p.read_bytes()).hexdigest()))
print('old',collections.Counter(a['old'] for a in diagout),'sig,full,reset,policy',collections.Counter((a['sig'],a['full'],a['reset'],a['policy']) for a in diagout))
with (e/'signatures.csv').open('w') as fp:
 w=csv.DictWriter(fp,fieldnames=diagout[0]);w.writeheader();w.writerows(diagout)
for f in sorted(z.glob('evidence/*/*.log')):
 raw=f.read_text()
 if 'frame_sha256 pts=' not in raw:continue
 for name in ['av1-1080p-8bit','av1-4k-10bit']:
  section=raw.split('=== video:'+name)[1].split('\n=== ')[0]
  data=re.findall(r'frame_sha256 pts=(-?\d+/\d+) ([a-f0-9]{64})',section)
  actual=[h for t,h in sorted((Fraction(t),h) for t,h in data)]
  ref=[ln.split()[-1] for ln in next(base.glob('20261201-AV1*/05-*/samples/'+name+'.software.framehash')).read_text().splitlines() if ln.startswith('0,')]
  print(f.name,name,len(actual),len(set(Fraction(t) for t,h in data)),len(ref),actual==ref,'using_hw=yes' in section)
f=z/'evidence/post-reboot-v9az/native-heavy-r2.csv'
a=[{k:float(v) for k,v in r.items()} for r in csv.DictReader(f.open())]
for j,r in enumerate(a):
 r['elapsed']=r['host_t']-a[0]['host_t']
 r['skipped']=max(0,int((r['tick_seq']-a[j-1]['tick_seq'])/2)-1)
 r['before_commit']=(r['commit_t']-r['host_t'])*1000
 r['post_gpu']=(r['presented_t']-r['gpu_end_t'])*1000
for k in ['pre_gpu_ms','present_dt_ms','drawable_wait_ms','gpu_ms','before_commit','post_gpu','skipped']:
 print(k,'max',round(max(r[k] for r in a),4))
slow=[r for r in a if r['present_dt_ms']>33]
print('dt>33',len(slow),'same row pre>10',sum(r['pre_gpu_ms']>10 for r in slow),'pre range',min(r['pre_gpu_ms'] for r in slow),max(r['pre_gpu_ms'] for r in slow))
print('total skipped',sum(r['skipped'] for r in a))
with (e/'second.csv').open('w') as fp:
 print('start_s,count,dt_over33,pre_over10,skipped,peak_pre_ms,peak_gpu_ms,peak_dt_ms',file=fp)
 for sec in range(30):
  rr=[r for r in a if int(r['elapsed'])==sec]
  print(sec,len(rr),sum(r['present_dt_ms']>33 for r in rr),sum(r['pre_gpu_ms']>10 for r in rr),sum(r['skipped'] for r in rr),*(max(r[k] for r in rr) for k in ['pre_gpu_ms','gpu_ms','present_dt_ms']),sep=',',file=fp)
