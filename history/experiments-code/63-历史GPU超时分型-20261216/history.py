from reports import reports,dt
import subprocess,json,re
def rows(d,expr):
 t=lambda a:(d+dt.timedelta(seconds=a)).strftime('%F %T')
 p=subprocess.Popen(['/usr/bin/log','show','--style','ndjson','--info','--start',t(-13),'--end',t(6),'--predicate',expr],stdout=subprocess.PIPE,text=True)
 for l in p.stdout:
  try:x=json.loads(l)
  except ValueError:continue
  if 'threadID' in x: yield x
 if p.wait():raise RuntimeError(d)
for d,sig,*_ in reports():
 data=[]
 for x in rows(d,'process == "kernel" AND (eventMessage CONTAINS "waitForStamp" OR eventMessage CONTAINS "GPURestartDequeued" OR eventMessage CONTAINS "GPURestartBegin" OR eventMessage CONTAINS "GPURestartEnd")'):
  text=x.get('eventMessage','')
  k=next((v for v in ['initial wait','timeout waiting','GPURestartDequeued','GPURestartBegin','GPURestartEnd'] if v in text),None)
  if k:data.append([k,x['threadID'],x['machTimestamp'],x['timestamp'],re.findall(r'(stampIdx|type|waitingOnIdx|stamp|gpu_stamp)[= ](\d+)',text)])
 tids={r[1] for r in data}
 owners={}
 if tids:
  for x in rows(d,'process == "WindowServer" AND ('+' OR '.join('threadID == '+str(t) for t in tids)+')'):
   key=x['threadID']
   owners.setdefault(key,[]).append(x['machTimestamp'])
 print(json.dumps([str(d),sig,data,owners]),flush=True)
