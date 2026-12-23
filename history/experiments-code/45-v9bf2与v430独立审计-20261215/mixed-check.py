import subprocess as sp, struct, os, time, json, re
from pathlib import Path
def snapshot():
    b=sp.check_output(['/usr/sbin/sysctl','-b','debug.xepm.sensors'])
    temp=struct.unpack_from('<4I',b)[3]
    keys=('xe-rec-resets','xe-wake-timeout-count','xe-stranded-null-timeouts','xe-fw-underflow','xe-fw-leakdrops','xe-rcs-q-past-tail')
    result=sp.check_output(['/usr/sbin/ioreg','-r','-c','IntelAccelerator','-w','0'],text=True)
    stats={k:int(re.search('"'+k+r'"\s*=\s*(\d+)',result)[1]) for k in keys}
    print(time.strftime('%F %T'),temp,stats,flush=True)
    assert not any(stats[k] for k in keys[:-1]) and temp < 95
    return temp
for q in [1,4,8]:
    for i in range(12):
        if snapshot()<=88:break
        time.sleep(1)
    else:raise RuntimeError('warm')
    p=sp.run([str(Path('mixed').resolve()),str(q),'100'],env=dict(os.environ,V9MTL_INITFIX_LOG='1'),capture_output=True,text=True,timeout=15)
    print(p.returncode,p.stdout,p.stderr[:800],flush=True)
    assert p.returncode==0 and re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',p.stderr)==['v4.30']
    time.sleep(1.1)
    snapshot()
