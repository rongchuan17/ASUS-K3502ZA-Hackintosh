"""Bounded persistent read-only reader. Never requests sleep/wake or assertions."""
import argparse
import datetime
import json
import os
from pathlib import Path
import re
import signal
import struct
import subprocess
import time
from sleep_trace_s2 import decode, EVENTS

EVENTS.update({60:'pmgate-close',61:'pmgate-drained',62:'pmgate-native-will-return',
               63:'pmgate-native-did-entry',64:'pmgate-native-did-return',
               65:'pmgate-engine-start-observed',66:'pmgate-reopened'})

def run(argv):
    p = subprocess.run(argv, capture_output=True, text=True, timeout=4)
    if p.returncode: raise RuntimeError(p.stderr[:300])
    return p.stdout

def write(handle, value):
    handle.write(json.dumps(value, ensure_ascii=False) + '\n')
    handle.flush(); os.fsync(handle.fileno())

def snapshot():
    text = run(['/usr/sbin/ioreg','-p','IOService','-l','-d','1'])
    if '"asus-pmgate-route-state" = "verified"' not in text:
        raise RuntimeError('S4 verified route property absent')
    blobs = {}
    for name, length in [('asus-pmgate-state',24),('asus-pmgate-diag',120)]:
        m = re.search(r'"'+name+r'"\s*=\s*<([0-9a-fA-F ]+)>',text)
        if not m or len(bytes.fromhex(m[1])) != length:
            raise RuntimeError(name+': missing or unsupported ABI')
        blobs[name] = bytes.fromhex(m[1]).hex()
    trace = decode(text)
    return blobs, trace

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--seconds',type=int,default=240)
    parser.add_argument('--probe',action='store_true',help='one read only, then exit')
    a = parser.parse_args()
    if not 1 <= a.seconds <= 300: parser.error('seconds must be 1..300')
    signal.signal(signal.SIGHUP,signal.SIG_IGN)
    a.out.mkdir(parents=True,exist_ok=False)
    boot = run(['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).strip()
    loaded = run(['/usr/bin/kmutil','showloaded','--list-only'])
    if '9034FDAD-7F3C-3CA5-86F4-BACDDAC6EAB8' not in loaded:
        raise RuntimeError('Exact S4 loaded identity absent')
    deadline = time.time()+a.seconds
    seen = set(); failures = 0; count = 0
    with (a.out/'memory-heartbeat.jsonl').open('a') as hb, (a.out/'events.jsonl').open('a') as events:
        while time.time() < deadline and not (a.out/'stop').exists():
            start = time.monotonic()
            try:
                blobs, trace = snapshot()
                now = datetime.datetime.now(datetime.timezone.utc).isoformat()
                # Persist phase transitions immediately; heartbeat every second.
                for item in trace['events']:
                    key = (item['sequence'],item['uptime_ns'])
                    if key not in seen:
                        seen.add(key); write(events,dict(captured_utc=now,boot=boot,**item))
                if count % 5 == 0 or a.probe:
                    write(hb,dict(captured_utc=now,boot=boot,pid=os.getpid(),
                                  sequence=trace['next_sequence'],**blobs))
                if not (a.out/'ready.json').exists():
                    with (a.out/'ready.json').open('w') as f:
                        write(f,dict(pid=os.getpid(),boot=boot,seconds=a.seconds,probe=a.probe,
                                     power_action=False,first_sequence=trace['next_sequence']))
                count += 1
            except (RuntimeError,ValueError,subprocess.TimeoutExpired) as e:
                failures += 1
                write(hb,dict(error=str(e),time=time.time(),boot=boot))
                if failures >= 5: break
            if a.probe: break
            time.sleep(max(0,0.2-(time.monotonic()-start)))
    with (a.out/'finished.json').open('w') as f:
        write(f,dict(time=time.time(),snapshots=count,events=len(seen),failures=failures,power_action=False))
    print('Read-only capture finished:',a.out)

if __name__ == '__main__': main()
