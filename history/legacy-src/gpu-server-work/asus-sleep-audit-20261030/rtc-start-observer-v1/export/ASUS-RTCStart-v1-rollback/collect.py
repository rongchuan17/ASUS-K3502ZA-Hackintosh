#!/usr/bin/env python3
"""Read-only post-boot collection. No power, NVRAM or EFI mutations."""
from pathlib import Path
import subprocess,datetime,json,plistlib
from zoneinfo import ZoneInfo
from decode import decode,from_plist
p=Path(__file__).resolve().parent
out=p/('collected-'+datetime.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S'))
out.mkdir();statuses={}
def run(n,args):
 r=subprocess.run(args,capture_output=True,timeout=30);(out/n).write_bytes(r.stdout);(out/(n+'.stderr')).write_bytes(r.stderr);statuses[n]=r.returncode;return r.stdout
run('system.txt',['/usr/sbin/sysctl','kern.bootsessionuuid','kern.boottime','kern.uuid','kern.bootargs'])
run('loaded.txt',['/usr/bin/kmutil','showloaded','--list-only'])
a=run('root-a.plist',['/usr/sbin/ioreg','-a','-d1','-p','IOService','-l'])
b=run('root-b.plist',['/usr/sbin/ioreg','-a','-d1','-p','IOService','-l'])
result={'read_only':True,'power_actions':[],'command_status':statuses}
expected=json.loads((p/'expected-baseline.json').read_text())
system=(out/'system.txt').read_text();loaded=(out/'loaded.txt').read_text()
result['module_uuid_checks']={k:any(k in line.split() and v in line for line in loaded.splitlines()) for k,v in expected['modules'].items()}
result['kernel_uuid_matches']=('kern.uuid: '+expected['kernel_uuid']) in system
args=[line.split(':',1)[1].split() for line in system.splitlines() if line.startswith('kern.bootargs:')]
result['boot_args_match']=args==[expected['boot_args']]

try:
 x,y=from_plist(a),from_plist(b);(out/'observer.raw').write_bytes(x)
 result.update(decode(x));result['core_qualification_checks_pass']=result['qualification_checks_pass'];result['two_saved_property_reads_identical']=x==y
 root=plistlib.loads(a);root=root[0] if isinstance(root,list) else root
 result['runtime_properties']={k:root.get(k) for k in expected['properties']}
 result['baseline_properties_match']=result['runtime_properties']==expected['properties']
 result['qualification_checks_pass']=bool(result['core_qualification_checks_pass'] and x==y and
     all(result['module_uuid_checks'].values()) and result['kernel_uuid_matches'] and result['boot_args_match'] and
     result['baseline_properties_match'] and all(v==0 for v in statuses.values()))
except Exception as e:
 result.update(qualification_checks_pass=False,error=str(e))
(out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'out':str(out),'raw':result.get('raw_first_returns'),'qualification_checks_pass':result['qualification_checks_pass'],'warning':'Loaded identity, boot marker, UI/BCS/daily function checks must also pass; not permission to sleep.'},ensure_ascii=False,indent=2))
