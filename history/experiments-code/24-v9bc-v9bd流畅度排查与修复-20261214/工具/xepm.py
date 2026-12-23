import subprocess as sp,struct,json,time
from pathlib import Path
keys='epp high_pri_credits pri_boost rcs_single_el single_el fw_grace_ms submit_diag async_idle async_ccs'.split()
def conf():
 return {k:int(sp.check_output(['/usr/sbin/sysctl','-n','debug.xepm.'+k])) for k in keys}
def rapl():
 d=sp.check_output(['/usr/sbin/sysctl','-b','debug.xepm.sensors'])
 ver,n,tj,temp=struct.unpack_from('<4I',d);bits,_,pkg,ia,gt=struct.unpack_from('<IIQQQ',d,80)
 if ver!=1 or not (1<=bits<=31):raise ValueError((ver,bits,len(d)))
 return dict(t=time.monotonic(),temp=temp,tj=tj,bits=bits,pkg=pkg,ia=ia,gt=gt)
def watts(x,y):
 return {k:round(((y[k]-x[k])&0xffffffff)/(2**x['bits'])/(y['t']-x['t']),2) for k in ('pkg','ia','gt')}
if __name__=='__main__':
 print(conf(),flush=True)
 print(sp.check_output(['/usr/local/libexec/k3502za-refresh-agent','--status'],text=True))
 a=rapl();print(a);time.sleep(2);b=rapl();print(b,watts(a,b))
