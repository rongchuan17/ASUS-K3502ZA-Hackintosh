from pathlib import Path
import subprocess,concurrent.futures,json,os
out=Path(__file__).resolve().parent
jobs=[('lag-windowserver.sample.txt',['/usr/bin/sample','207','2']),('lag-gpu-power.txt',['/usr/bin/powermetrics','--samplers','gpu_power','-i','1000','-n','3']),('lag-dmesg.txt',['/sbin/dmesg'])]
def run(job):
 name,args=job
 try:r=subprocess.run(args,capture_output=True,text=True,timeout=15);(out/name).write_text(r.stdout+'\n'+r.stderr);return {'name':name,'exit':r.returncode}
 except subprocess.TimeoutExpired:return {'name':name,'timeout':True}
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as e:results=list(e.map(run,jobs))
(out/'lag-collection-status.json').write_text(json.dumps(results,indent=2));print(json.dumps(results))
