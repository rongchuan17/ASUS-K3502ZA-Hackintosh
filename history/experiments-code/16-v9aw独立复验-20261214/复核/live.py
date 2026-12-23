from rings import rings
"""Collect only selected graphics state. No writes to device settings."""
import subprocess as sp, json, plistlib, struct, datetime, sys, pathlib, re
def get(*args):
    return sp.check_output(args,timeout=30)
def node(*args):
    obj=plistlib.loads(get('/usr/sbin/ioreg','-a','-l',*args))
    return obj[0] if isinstance(obj,list) else obj
def sample():
    a=node('-r','-n','IntelAccelerator')
    r=node('-d','1')
    fmt={'asus-gpu-reset-v1':'next','asus-ui-timeout-v1':'next busy','asus-bcs-wake-source-v1':'next frozen','asus-bcs-batch-v8':'next'}
    res={"rings":rings(r),"time":datetime.datetime.now().astimezone().isoformat(),
         'boot':get('sysctl','-n','kern.boottime').decode().strip(),
         'power':get('pmset','-g','batt').decode().splitlines()[0],
         'xepm':{l.split(':')[0].split('.')[-1]:int(l.split(':')[1]) for l in get('sysctl','debug.xepm').decode().splitlines() if ': ' in l},
         'gpu':{k:v for k,v in a.items() if k.startswith('xe-') and re.search('fw-|fwack|reset|rec-|csb|rcs|bcs|timeout|rowchk|forcewake|blitfix|ccs|wake-|perf-|cap-',k) and type(v) in (int,bool,str) and len(str(v))<95 and not re.search('caller|addr|ptr-raw',k)},
         'root':{k:v for k,v in r.items() if k.startswith(('asus-console-','asus-shutdown-','asus-bcs-','asus-ui-timeout-')) and type(v) in (bool,int,str)},
         'trace':{k:dict(zip(keys.split(),struct.unpack_from('<8I',r[k])[3:6:2])) for k,keys in fmt.items() if k in r},
         'reports_since_boot':sorted(p.name for p in pathlib.Path('/Library/Logs/DiagnosticReports').glob('*') if (p.suffix in ('.gpuRestart','.panic') or p.name.startswith(('WindowServer','panic-','Kernel_'))) and p.stat().st_mtime>=int(get('sysctl','-n','kern.boottime').split()[3].strip(b','))),
         'ws':get('ps','-axo','pcpu,rss,comm').decode().splitlines()}
    res['ws']=[line.split()[:2] for line in res['ws'] if line.endswith('/WindowServer')]
    return res
print(json.dumps(sample(),indent=2,sort_keys=True))
