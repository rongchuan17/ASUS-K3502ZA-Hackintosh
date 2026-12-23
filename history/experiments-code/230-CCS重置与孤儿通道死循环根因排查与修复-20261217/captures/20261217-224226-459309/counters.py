import subprocess as sp, time, datetime as dt, json, re,os
from pathlib import Path
t0=time.monotonic()
with open("counters.jsonl","x") as f:
 last=None
 while time.monotonic()-t0<78 and not Path('stop').exists():
  s=dt.datetime.now().isoformat(timespec='milliseconds')
  try:
   r=sp.check_output(['/usr/sbin/ioreg','-r','-n','IntelAccelerator','-d1','-w0','-l'],text=True,timeout=4,errors='replace')
   d={k:int(v) for k,v in re.findall(r'"xe-((?:perf-rb-submits-|ccs-|wake-|rec-|stranded-|rcs-idle-wait-|gpu-reset-|gt-|fw-|bcs5-|csb-|rcs-|perf-)[\w-]+)" = (\d+)',r)}
   vals=[d[k] for k in ('perf-rb-submits-ccs','rec-resets','wake-timeout-count','stranded-null-timeouts','ccs-resume-notifies','ccs-duplicate-null')]
   if last!=vals:print(s,*vals,flush=True)
   last=vals
  except Exception as e:
   d={'error':type(e).__name__};print(s,d,flush=True)
  f.write(json.dumps(dict(at=s,ms=dt.datetime.now().isoformat(timespec='milliseconds'),xe=d))+'\n');f.flush()
  if last and any(last[1:]):os.fsync(f.fileno())
  time.sleep(5)
