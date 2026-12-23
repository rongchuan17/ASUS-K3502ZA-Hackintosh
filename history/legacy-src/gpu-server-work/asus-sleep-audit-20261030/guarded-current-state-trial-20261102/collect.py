"""Post-test read-only collection. Does not restore files or invoke power actions."""
from pathlib import Path
import subprocess,json,datetime,shutil
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parent
arm=json.loads((ROOT/'armed.json').read_text());now=datetime.datetime.now(ZoneInfo('Asia/Shanghai'))
out=ROOT/('after-'+now.strftime('%Y%m%d-%H%M%S'));out.mkdir();rows=[]
start=datetime.datetime.fromisoformat(arm['armed_local']).strftime('%Y-%m-%d %H:%M:%S')
for name,argv in [('boot',['/usr/sbin/sysctl','kern.bootsessionuuid','kern.boottime']),('guard',['/usr/sbin/sysctl','-b','debug.ngreen_asus_timing_guard']),('loaded',['/usr/bin/kmutil','showloaded','--list-only']),('pmset-log',['/usr/bin/pmset','-g','log']),('stats',['/usr/bin/pmset','-g','stats']),('properties',['/usr/sbin/ioreg','-l','-w0']),('power-window',['/usr/bin/log','show','--start',start,'--style','json','--predicate','process == "kernel" OR process == "powerd"'])]:
    p=subprocess.run(argv,capture_output=True);(out/(name+'.raw')).write_bytes(p.stdout);(out/(name+'.stderr')).write_bytes(p.stderr);rows.append({'name':name,'argv':argv,'returncode':p.returncode,'bytes':len(p.stdout)})
reports=out/'reports';reports.mkdir();copied=[]
for folder in [Path('/Library/Logs/DiagnosticReports'),Path.home()/'Library/Logs/DiagnosticReports']:
    if not folder.is_dir():continue
    for p in folder.glob('*'):
        if not p.is_file() or not any(term in p.name.lower() for term in ['panic','sleep wake','sleepwake']):continue
        if arm['report_inventory_before'].get(str(p))==p.stat().st_mtime_ns:continue
        target=reports/(str(len(copied))+'-'+p.name);shutil.copyfile(p,target);copied.append({'source':str(p),'saved':str(target)})
result={'collected_local':now.isoformat(),'case_uuid':arm['case_uuid'],'armed_boot':arm['boot_uuid'],'commands':rows,'reports':copied,'physical_writes':[],'power_actions':[]}
(out/'capture.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');(ROOT/'latest-after.txt').write_text(str(out)+'\n');print(json.dumps({'output':str(out),'new_reports':len(copied),'power_actions':[]}))
