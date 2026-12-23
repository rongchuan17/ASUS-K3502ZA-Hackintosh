from pathlib import Path
import datetime,json,sys,subprocess as sp,plistlib,time
f=Path(__file__).resolve().parent;e=f.parent/'证据';base=f.parents[1];z,=(base/'07-增量诊断').glob('20261214-v9az-*重载*')
sys.path.insert(0,str(z/'deploy'))
import deploy_v9az as d
def get(args):return sp.check_output(args,text=True,timeout=25).strip()
def check(tag):
 v=d.cmd_verify_post_reboot(Path('/'),check_runtime=True,expected_uuid=d.EXPECTED_MODULE_UUID,candidate_root=z)
 v['read_at']=datetime.datetime.now().isoformat()
 (e/(tag+'.json')).write_text(json.dumps(v,indent=2))
 a=v['runtime_details'];print(tag,v['read_at'],a['boot_session'],a['loaded_uuid'],v['install_status'],v['runtime_status'],a['wake_epoch'],a['zero_counters'],flush=True)
def point():
 accel=plistlib.loads(sp.check_output(['ioreg','-a','-l','-r','-n','IntelAccelerator'],timeout=15))
 if type(accel)==list:accel=accel[0]
 return dict(time=datetime.datetime.now().isoformat(),xe={k:v for k,v in accel.items() if type(v) in (int,bool) and k.startswith(('xe-fw-grace','xe-rec-801','xe-rec-resets','xe-boot-fw','xe-rec-wa','xe-fwack','xe-perf-rb-submits','xe-wake-timeout','xe-wake-epoch','xe-gpu-reset-diag','xe-csb-sem-fix-n'))})
check('start')
print(get(['sysctl','kern.boottime','kern.bootsessionuuid']),get(['pmset','-g','batt']),get(['pmset','-g','therm']),flush=True)
for i in range(31):
 with (e/'observe.jsonl').open('a') as w:print(json.dumps(point()),file=w)
 if i<30:time.sleep(2)
check('end')
