from pathlib import Path
import subprocess,concurrent.futures,datetime,json
R=Path(__file__).resolve().parent;out=R/'sleep1-log-evidence';out.mkdir(exist_ok=True)
cmds={'boot-time':['/usr/sbin/sysctl','kern.boottime','kern.bootsessionuuid'],'pmset-log':['/usr/bin/pmset','-g','log'],'pmset-assertions':['/usr/bin/pmset','-g','assertions'],'shutdown-log':['/usr/bin/log','show','--last','1h','--info','--style','syslog','--predicate','process == "kernel" AND (eventMessage CONTAINS[c] "shutdown cause" OR eventMessage CONTAINS[c] "Sleep failure" OR eventMessage CONTAINS[c] "hibernate" OR eventMessage CONTAINS[c] "Wake reason")']}
def run(item):
 n,cmd=item;p=subprocess.run(cmd,capture_output=True,timeout=90);(out/(n+'.raw')).write_bytes(p.stdout);(out/(n+'.stderr')).write_bytes(p.stderr);s=p.stdout.decode(errors='replace')
 if n=='pmset-log':s='\n'.join(x for x in s.splitlines() if x.startswith('2026-11-05') and any(k.lower() in x.lower() for k in ['sleep','wake','start','failure','shutdown','hibernate']))[-18000:]
 return {'name':n,'rc':p.returncode,'text':s[-18000:]}
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
 for row in pool.map(run,cmds.items()):print(json.dumps(row,ensure_ascii=False),flush=True)
reports=[]
for root in [Path('/Library/Logs/DiagnosticReports'),Path.home()/'Library/Logs/DiagnosticReports']:
 try:
  for p in root.glob('*'):
   if p.is_file() and any(s in p.name.lower() for s in ['panic','sleep','shutdown','kernel']):reports.append({'path':str(p),'modified':p.stat().st_mtime})
 except PermissionError:pass
reports=sorted(reports,key=lambda x:x['modified'],reverse=True)[:12];(out/'reports.json').write_text(json.dumps(reports,indent=2)+'\n');print(json.dumps({'reports':reports}))
