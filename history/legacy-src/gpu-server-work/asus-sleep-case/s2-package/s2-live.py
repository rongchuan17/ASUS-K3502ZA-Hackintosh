#!/usr/bin/env python3
"""Bounded read-only live collector. No sleep/wake request or power assertion."""
import argparse,datetime,json,os,pathlib,re,subprocess,time
from sleep_trace_s2 import decode

def run(args,timeout=3):
 try:
  p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
  return p.returncode,p.stdout.decode(errors='replace')
 except subprocess.TimeoutExpired:return 124,'capture timed out'
def main():
 # sudo authenticates in the invoking terminal's session first. Only then
 # detach the collector; detaching before sudo loses a tty-scoped timestamp.
 try:os.setsid()
 except PermissionError:pass  # already a session/process-group leader
 p=argparse.ArgumentParser();p.add_argument('out',type=pathlib.Path);p.add_argument('--seconds',type=int,default=180);a=p.parse_args()
 if not 1<=a.seconds<=180:raise SystemExit('seconds must be 1..180')
 a.out.mkdir(exist_ok=True);deadline=time.time()+a.seconds;seen=set();oldlog=set();next_dmesg=0;next_heartbeat=0;failures=0
 with (a.out/'events.jsonl').open('a',buffering=1) as ev,(a.out/'kernel-power.jsonl').open('a',buffering=1) as log,(a.out/'heartbeat.jsonl').open('a',buffering=1) as heartbeat:
  while time.time()<deadline and not (a.out/'stop').exists():
   started=time.monotonic();rc,txt=run(['/usr/sbin/ioreg','-lw0','-d','1'])
   try:
    if rc:raise ValueError(txt[:200])
    state=decode(txt)
    changed=False
    for item in state['events']:
     key=(item['sequence'],item['uptime_ns'])
     if key not in seen:
      changed=True;seen.add(key);ev.write(json.dumps(dict(captured_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),**item))+'\n')
    if changed:ev.flush();os.fsync(ev.fileno())
    if time.monotonic()>=next_heartbeat:
     next_heartbeat=time.monotonic()+1
     heartbeat.write(json.dumps(dict(captured_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),last_sequence=state['next_sequence'],pid=os.getpid()))+'\n');heartbeat.flush();os.fsync(heartbeat.fileno())
    if not (a.out/'ready.json').exists():
     ready=a.out/'ready.json';ready.write_text(json.dumps(dict(pid=os.getpid(),seconds=a.seconds,first_next_sequence=state['next_sequence']))+'\n')
     with ready.open('rb') as f:os.fsync(f.fileno())
   except ValueError as e:
    failures+=1
    if failures<=5:log.write(json.dumps(dict(time=time.time(),error=str(e)))+'\n')
   if time.monotonic()>=next_dmesg:
    next_dmesg=time.monotonic()+0.5;rc,txt=run(['/sbin/dmesg'])
    if rc:
     if failures<=5:log.write(json.dumps(dict(time=time.time(),dmesg_error=txt[:300]))+'\n')
    else:
     matches={line for line in txt.splitlines() if re.search(r'PMRD:|FBDPMS|ASUS-SLEEP|prepareTo(?:Enter|Exit)(?:Sleep|Wake)|panic|Sleep Wake|hibernate|GPURestart|GPU hang|IOAF|GPUREC|no channel|stamp_idx|checkForProgress|eventTimeout',line,re.I)}
     changed_log=bool(matches-oldlog)
     for line in txt.splitlines():
      if line in matches and line not in oldlog:log.write(json.dumps(dict(captured_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),line=line))+'\n')
     oldlog=matches
    log.flush();os.fsync(log.fileno())
   if failures>=10 and not (a.out/'ready.json').exists():break
   time.sleep(max(0,0.2-(time.monotonic()-started)))
  ev.flush();os.fsync(ev.fileno());log.flush();os.fsync(log.fileno())
 (a.out/'finished.json').write_text(json.dumps(dict(time=time.time(),events=len(seen),read_failures=failures))+'\n')
if __name__=='__main__':main()
