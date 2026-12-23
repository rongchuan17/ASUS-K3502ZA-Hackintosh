"""Read direct system fault counters, including failed health results. No workloads."""
from context import *
import plistlib
def snap(label):
 current=v.d.collect_runtime_health(expected_uuid=post.uid,expected_build_tag=post.tag)
 top=plistlib.loads(sp.check_output(['/usr/sbin/ioreg','-a','-l','-r','-n','IntelAccelerator'],timeout=20))[0]
 obs={k:y for k,y in top.items() if k.startswith(('xe-','asus-')) and isinstance(y,(int,str,bool)) and len(str(y))<=180}
 s=dict(current=current,when=time.time(),observed=obs,fan=json.loads(sp.check_output(['/usr/local/bin/asusfan','snapshot'])),thermal=rapl(),mode=conf(),hz=sp.check_output(['/usr/local/libexec/k3502za-refresh-agent','--status'],text=True).strip(),lib=sha(Path('/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib')))
 save(out/(label+'.json'),s)
 print(current['boot_session'],current['runtime_status'],current['zero_counters'],s['thermal']['temp'],len(obs),flush=True)
if __name__=='__main__':snap(sys.argv[1])
