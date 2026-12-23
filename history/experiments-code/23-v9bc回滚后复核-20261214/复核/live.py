from pathlib import Path
import datetime,json,sys,subprocess as sp,plistlib,time
f=Path(__file__).resolve().parent;e=f.parent/'证据';base=f.parents[1];z,=(base/'07-增量诊断').glob('20261214-v9bc-审计*')
sys.path.insert(0,str(z/'deploy'))
import deploy_v9bc as d
def get(args):return sp.check_output(args,text=True,timeout=25).strip()
def check(tag):
 v=d.cmd_verify_post_reboot(Path('/'),check_runtime=True,expected_uuid=d.EXPECTED_MODULE_UUID,candidate_root=z)
 v['read_at']=datetime.datetime.now().isoformat()
 (e/(tag+'.json')).write_text(json.dumps(v,indent=2))
 a=v['runtime_details'];print(tag,v['read_at'],a['boot_session'],a['loaded_uuid'],v['install_status'],v['runtime_status'],a['wake_epoch'],a['zero_counters'],flush=True)
import re
def point():
 data=get([str(f/'sensors')]).splitlines()
 temps={l[:4]:int(l.split('=')[-1],16)/256 for l in data if 'sp78' in l}
 rpm=float(next(l for l in data if 'RPM' in l).split('value=')[1].split()[0])
 cpu=list(map(int,data[0].split()[1:]))
 idle=min(map(int,re.findall(r'"HIDIdleTime" = (\d+)',get(['ioreg','-r','-c','IOHIDSystem','-d1']))))/1e9
 accel=plistlib.loads(sp.check_output(['ioreg','-a','-l','-r','-n','IntelAccelerator'],timeout=15))[0]
 return dict(time=datetime.datetime.now().isoformat(),t=time.monotonic(),idle=idle,temps=temps,rpm=rpm,cpu=cpu,util=accel['PerformanceStatistics'].get('Device Utilization %'),xe={k:v for k,v in accel.items() if type(v) in (int,bool) and k.startswith(('xe-fw-','xe-rec-','xe-wa-','xe-fwack','xe-perf-rb-submits','xe-wake-timeout','xe-wake-epoch','xe-gpu-reset-diag','xe-csb-sem-fix-n'))})
def ambient():
 print(get(['sysctl','kern.boottime','kern.bootsessionuuid']),get(['pmset','-g','batt']),get(['pmset','-g','therm']),flush=True)
check('start');ambient()
t=time.monotonic()
with (e/'live.jsonl').open('w') as w:
 for i in range(31):
  time.sleep(max(0,t+i*2-time.monotonic()))
  a=point()
  print(json.dumps(a),file=w,flush=True)
  if i%10==0:print(i,a['temps'],a['rpm'],a['idle'],flush=True)
check('end');ambient()
