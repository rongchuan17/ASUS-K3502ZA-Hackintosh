"""Read-only ordinary boot evidence. Does not perform power actions."""
from pathlib import Path
import subprocess,json,plistlib,struct,datetime,concurrent.futures
R=Path(__file__).resolve().parent
out=R/('boot-check-'+datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y%m%d-%H%M%S'));out.mkdir()
commands={
'boot':['/usr/sbin/sysctl','-n','kern.bootsessionuuid'],
'args':['/usr/sbin/sysctl','-n','kern.bootargs'],
'loaded':['/usr/bin/kmutil','showloaded','--list-only'],
'root':['/usr/sbin/ioreg','-a','-l','-p','IOService','-d','1'],
'guard':['/usr/sbin/sysctl','-b','debug.ngreen_asus_timing_guard'],
'fan':['/usr/sbin/ioreg','-a','-l','-r','-c','AsusK35FanControl'],
'accel':['/usr/sbin/ioreg','-a','-l','-r','-c','IntelAccelerator'],

'power':['/usr/bin/pmset','-g','custom']}
def run(item):
 name,cmd=item;p=subprocess.run(cmd,capture_output=True,timeout=90);(out/(name+'.raw')).write_bytes(p.stdout);(out/(name+'.stderr')).write_bytes(p.stderr);return name,p
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:results=dict(pool.map(run,commands.items()))
root=plistlib.loads(results['root'].stdout)
if isinstance(root,list):root=root[0]
markers={'asus-bcs-build':'v9-bcs-legacy-optin','asus-bcs-legacy-route':True,'asus-sleepdiag-nvramfix-state':'applied','asus-d13tc2-state':'applied-21-sites','asus-ui-timeout-installed':True,'asus-ui-timeout-build':'ui-timeout-v1-on-v9'}
loaded=results['loaded'].stdout.decode(errors='replace');args=results['args'].stdout.decode(errors='replace').strip()
s3_flush_state=root.get('asus-s3-cache-flush-state');ec_state=root.get('asus-ec-deepsleep-state');ec_build=root.get('asus-ec-deepsleep-build')
guard=struct.unpack('<8I',results['guard'].stdout) if len(results['guard'].stdout)==32 else None
ng=[s for s in loaded.splitlines() if 'com.StezzaPilot.NootedGreen' in s]
def walk(n):
 if isinstance(n,list):
  for v in n:yield from walk(v)
 if isinstance(n,dict):
  yield n
  yield from walk(n.get('IORegistryEntryChildren',[]))
fan=plistlib.loads(results['fan'].stdout) if results['fan'].stdout else []
fan_states=[n.get('State',{}) for n in walk(fan) if n.get('IOObjectClass')=='AsusK35FanControl']
accel=plistlib.loads(results['accel'].stdout) if results['accel'].stdout else []
probe={k:v for k,v in root.items() if k.startswith('asus-reset-') and not isinstance(v,bytes)}
checks={'commands_passed':all(p.returncode==0 for p in results.values()),'candidate_loaded':len(ng)==1 and '841317D2-BE7A-377D-8BCE-F81ECCCE9B99' in ng[0],'s3_flush_argument':'-ngreenasuss3flush' in args.split(),'call_site_applied':s3_flush_state=='applied','ec_experiment_disabled':'-ngreenecdeepsleep' not in args.split() and ec_state is None,'six_repairs':all(root.get(k)==v for k,v in markers.items()),'timing_guard':guard==(1,32,1,1,1,1,0,0),'accelerator_present':bool(accel),'fan_passive':len(fan_states)==1 and fan_states[0].get('LeaseActive') is False and fan_states[0].get('RecoveryRequired') is False,'probe_valid':probe.get('asus-reset-pmcon-valid')==1 and probe.get('asus-reset-ec-status')==1}
end=subprocess.run(commands['boot'],capture_output=True,check=True).stdout;checks['same_boot']=end==results['boot'].stdout
report={'boot_uuid':end.decode().strip(),'checks':checks,'loaded_NG':ng,'markers':{k:root.get(k) for k in markers},'guard':guard,'fan_states':fan_states,'probe_status':probe,'ec_deepsleep_state':ec_state,'ec_deepsleep_build':ec_build,'command_returncodes':{k:p.returncode for k,p in results.items()},'s3_cache_flush_state':s3_flush_state,'daily_functions_user_confirmed':False,'software_checks_passed':all(checks.values()),'ordinary_boot_qualified':False,'power_actions':[],'EFI_writes':[]}
(out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');(R/'latest-boot-check.txt').write_text(str(out)+'\n');print(json.dumps(report,ensure_ascii=False,indent=2))
