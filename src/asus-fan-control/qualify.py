#!/usr/bin/env python3
"""One bounded, explicitly authorized factory-preset test. Requires root."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess
import time
import zoneinfo

BASE=Path(__file__).resolve().parent
TOOL=BASE/'release/tools/asusfan'
CASE=Path(json.loads((BASE/'current-case.json').read_text())['case_directory']).resolve()
if os.geteuid()!=0:raise SystemExit('Administrator privileges required.')
if CASE.parent!=(BASE/'cases').resolve():raise SystemExit('Unexpected case directory.')
expected=json.loads((BASE/'build/sha256.json').read_text())['build/asusfan']
if hashlib.sha256(TOOL.read_bytes()).hexdigest()!=expected:raise SystemExit('Tool hash mismatch.')
samples=[]
started=False
original=None

def stamp():return datetime.datetime.now(zoneinfo.ZoneInfo('Asia/Shanghai')).isoformat()
def save(name,value):
    (CASE/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def phase(value):save('phase.json',{'phase':value,'time':stamp(),'hardware_write_started':started})
def invoke(*args):
    p=subprocess.run([str(TOOL),*args],capture_output=True,text=True)
    try:state=json.loads(p.stdout)
    except Exception:raise RuntimeError(f'{args}: no parseable driver state: {p.stderr[:400]}')
    sample={'time':stamp(),'monotonic':time.monotonic(),'command':list(args),'exit':p.returncode,'stderr':p.stderr,'state':state}
    samples.append(sample);save('samples.json',samples)
    if p.returncode:raise RuntimeError(f'{args}: {p.stderr.strip()} / {state.get("LastResult")}')
    return state
def valid(s):
    if s.get('Build')!='k35fan-v1-factory-lease' or not s.get('FirmwareMatched') or not s.get('ProfileValid') or s.get('Stopping'):
        raise RuntimeError('Driver/firmware/profile is not qualified.')
    if s.get('RecoveryRequired'):raise RuntimeError('Driver reports recovery required.')
    t=s.get('ECReportedCPUTemperatureC')
    if t is not None and t>=95:raise RuntimeError('Temperature stop condition reached; end test.')

failure=None
try:
    phase('baseline')
    for i in range(3):
        s=invoke('status');valid(s)
        if s.get('LeaseActive'):raise RuntimeError('An existing lease is active; refusing to take over.')
        if original is None:original=s['CurrentMode']
        if s['CurrentMode']!=original:raise RuntimeError('Profile changed during baseline.')
        if i<2:time.sleep(2)
    if original==2:raise RuntimeError('Already at factory performance preset; no increase test performed.')
    started=True;phase('applying-30-second-boost')
    s=invoke('boost','30');valid(s)
    if s.get('CurrentMode')!=2 or not s.get('LeaseActive') or s.get('OriginalMode')!=original:
        raise RuntimeError('Factory preset transition was not confirmed.')
    phase('boost-active')
    end=time.monotonic()+38
    while time.monotonic()<end:
        time.sleep(2)
        s=invoke('status');valid(s)
        if not s.get('LeaseActive'):
            if s.get('CurrentMode')!=original:raise RuntimeError('Lease ended at an unexpected preset.')
            phase('automatic-restore-observed')
            for _ in range(3):
                time.sleep(2);s=invoke('status');valid(s)
                if s.get('LeaseActive') or s.get('CurrentMode')!=original:raise RuntimeError('Restore did not remain stable.')
            break
    else:raise RuntimeError('Automatic restore was not observed within the test window.')
except Exception as e:
    failure=str(e)
finally:
    if started:
        try:
            last=invoke('status')
            if last.get('LeaseActive'):
                phase('explicit-recovery')
                last=invoke('restore')
            if last.get('LeaseActive') or last.get('RecoveryRequired'):
                failure=(failure+'; ' if failure else '')+'Recovery is not confirmed.'
        except Exception as e:
            failure=(failure+'; ' if failure else '')+str(e)
    result={'case_directory':str(CASE),'finished_at':stamp(),'hardware_write_started':started,
            'original_mode':original,'sample_count':len(samples),'factory_profile_and_restore_passed':failure is None,
            'failure':failure,'rpm_telemetry_validated':False,'fan_sound_observation':'pending user observation',
            'note':'Preset readback does not independently prove physical fan speed or CPU power changes.'}
    save('result.json',result);phase('complete' if failure is None else 'stopped')
    print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
if failure:raise SystemExit(1)
