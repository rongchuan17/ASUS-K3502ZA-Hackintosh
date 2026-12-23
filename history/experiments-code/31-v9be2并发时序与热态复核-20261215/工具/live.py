from pathlib import Path
import sys,subprocess as sp
scripts=Path(__file__).resolve().parent
root=scripts.parent
evidence=root/'证据'
prior=next(root.parent.glob('28-v9be2调度*'))
sys.path.insert(0,str(prior/'工具'))
from base import *
def snapshot(name):
 sid=sp.check_output(['/usr/sbin/sysctl','-n','kern.bootsessionuuid'],text=True).strip()
 hz=sp.check_output(['/usr/local/libexec/k3502za-refresh-agent','--status'],text=True).strip()
 current=post.state()
 check(sid==current['runtime_details']['boot_session'],'session')
 x=dict(session=sid,same=sid==boot,hz=hz,mode=conf(),state=current,thermal=rapl())
 save(evidence/(name+'.json'),x)
 print(sid,x['same'],hz,x['mode'],current['runtime_details']['loaded_uuid'],x['thermal']['temp'],current['runtime_details']['zero_counters'],flush=True)
 return x
if __name__=='__main__':snapshot(sys.argv[1])
