import time,datetime,json,subprocess as sp,plistlib,os,sys,struct,re
from pathlib import Path
f=Path(__file__).resolve().parent;e=f.parent/'证据'
def get(*cmd):return sp.check_output(cmd,timeout=10)
def sample():
 a=plistlib.loads(get('/usr/sbin/ioreg','-a','-r','-l','-n','IntelAccelerator'))[0]
 t=time.monotonic();wall=time.time()
 clients={str(u['IORegistryEntryID']):[u.get('IOUserClientCreator',''),u.get('accumulatedGPUTime',0),u.get('lastSubmittedTime',0)] for u in a.get('IORegistryEntryChildren',[]) if 'lastSubmittedTime' in u}
 s=get(str(f/'sensors')).decode().splitlines()
 cpu=list(map(int,s[0].split()[1:]))
 temps={l[:4]:int(l.split('=')[-1],16)/256 for l in s if 'sp78' in l}
 rpm=float(s[1].split('value=')[1].split()[0])
 top=[]
 for l in get('/bin/ps','-Aro','pid,pcpu,comm').decode().splitlines()[1:]:
  pid,pc,name=l.split(None,2)
  name=Path(name).name
  if len(top)<6 or float(pc)>1 or name in ['WindowServer','Codex (Aperitif)','Codex (Aperitif Renderer)','ChatGPT']:top.append([name,int(pid),float(pc)])
 idle=min(map(int,re.findall(r'"HIDIdleTime" = (\d+)',get('/usr/sbin/ioreg','-r','-c','IOHIDSystem','-d1').decode())))/1e9
 return dict(t=t,wall=wall,cpu=cpu,temps=temps,rpm=rpm,idle=idle,top=top,clients=clients,xe={k:v for k,v in a.items() if type(v) in (int,bool) and k.startswith(('xe-fw-','xe-perf-','xe-rec-resets','xe-rec-801-seen','xe-wake-timeout','xe-gpu-reset-diag','xe-rcs-single'))})
def series(n,path):
 t=time.monotonic()
 with path.open('x') as h:
  for i in range(n+1):
   time.sleep(max(0,t+i-time.monotonic()))
   print(json.dumps(sample(),ensure_ascii=False),file=h,flush=True)
if __name__=='__main__':
 print(get(str(f/'sensors')).decode())
 series(20,e/'baseline.jsonl')
