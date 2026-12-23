from extended import main,read
import json,struct,re,contextlib,sys,subprocess as sp
from run import temp
n=sys.argv[1]
with open(n+'.json','x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q3-slot3')
d=json.load(open(n+'.json'))
print(d['time'],d['issues'],d['observations'],temp())
print({k:v for k,v in d['counters'].items() if 'wait-timeout' in k or 'invalid' in k or 'idle-' in k or 'csb-' in k or k in ('wake-timeout-count','rec-resets','bcs5-count','gt-busy-pct')})
raw,=re.findall(r'"asus-bcs-wake-source-v1" = <([0-9a-fA-F]+)>',read('/usr/sbin/ioreg','-lw0'))
b=bytes.fromhex(raw)
magic,ver,cap,last,sz,frozen,idx,_=struct.unpack_from('<8I',b)
assert (magic,ver,cap,sz,len(b))==(0x31535742,1,4096,40,163872)
events=[r for j,r in enumerate(struct.iter_unpack('<IIQ6I',b[32:])) if r[0] and r[0]==r[-1] and (r[0]-1)%cap==j and (last-r[0])%2**32<cap]
print('wake',last,frozen,idx,len(events),min(r[2] for r in events),max(r[2] for r in events))
print('events',[(r[1],r[2],r[3],r[6],r[7]) for r in events if r[1] in (4510,4511,5001,9000)])
print(read('/usr/sbin/sysctl','debug.xepm.async_hw_waits','debug.xepm.bcs_idlw','debug.xepm.ccs_idlw'))
sys.exit(rc)
