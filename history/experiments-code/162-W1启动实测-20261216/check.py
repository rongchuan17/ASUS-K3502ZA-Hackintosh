from guard import *
import contextlib,struct
from map import parse
p=Path(sys.argv[1])
with p.with_suffix('.json').open('x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q5-slot3-gt1-q6-q7-w1')
d=json.loads(p.with_suffix('.json').read_text())
s=read('/usr/sbin/ioreg','-lw0')
raw,=re.findall('"asus-wait-map-v1" = <([0-9a-fA-F]+)>',s)
b=bytes.fromhex(raw)
with p.with_suffix('.bin').open('xb') as f:f.write(b)
n=struct.unpack_from('<I',b,12)[0]
print(d['time'],d['session'],d['tag'],rc,d['issues'],d['observations'],'W1',n,sorted(parse(b)),'Q4',d['rare']['faultCount'],'display',d['q7']['display']['end'])
assert d['session']==read('/usr/sbin/sysctl','-n','kern.bootsessionuuid').strip()!='3D20A88C-52F0-4F4A-8971-D4611720BCB3'
assert not(rc or n or d['rare']['faultCount'] or d['observations']!=json.load(open('boot.json'))['observations'])
ref=json.load(open('boot.json'))
assert d['session']==ref['session']
assert all(d['counters'][k]==v for k,v in ref['counters'].items() if k.startswith(('bcs5-','csb-')) or 'wait-timeout' in k)
