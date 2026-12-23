import json,struct,glob,collections
from pathlib import Path
buf=Path('epochs.bin').read_bytes()
assert len(buf)==4456 and struct.unpack_from('<5I',buf)==(0x50454b57,3,16,2,256)
times={}
for n in ['wh0-before','verify','finalcheck']:
 d=json.load(open(n+'.json'))
 assert d['session']==json.load(open('boot.json'))['session']
 for age,eng,reason,epoch in d['rare']['faultAgeModuloUs']:
  t=d['phase']['snapshot_ns']//1000-age
  offset=360+(epoch-1)*256
  seq,i,a,b,src,dst,result=struct.unpack_from('<IIQQIII',buf,offset)
  assert seq==epoch==i==struct.unpack_from('<I',buf,offset+252)[0] and result==0
  assert times.setdefault((epoch,reason),t)==t
  print(n,epoch,eng,reason,t,'ms since wake begin/end',round((t-a/1000)/1000,3),round((t-b/1000)/1000,3))
g=collections.defaultdict(list)
for p in glob.glob('../1[2-5]?-*/*.json'):
 if Path(p).stat().st_size>6000000:continue
 try:d=json.load(open(p))
 except ValueError:continue
 if not isinstance(d,dict) or not d.get('rare') or not d.get('session') or 'snapshot_ns' not in d.get('phase',{}):continue
 g[d['session']].append((d['phase']['snapshot_ns'],d['rare']['faultCount'],d['counters'].get('rcs-idle-wait-timeouts'),p))
for session,rows in g.items():
 print(session,len(rows),max(rows))
