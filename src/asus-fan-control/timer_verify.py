#!/usr/bin/env python3
"""Verify kernel expiry using cached reads only after the boost command exits."""
from pathlib import Path
import json
import os
import subprocess
import time

BASE=Path(__file__).resolve().parent
PARENT=Path(json.loads((BASE/'current-case.json').read_text())['case_directory']).resolve()
if PARENT.parent!=(BASE/'cases').resolve() or os.geteuid()!=0:raise SystemExit('Invalid context.')
CASE=PARENT/'timer-independent';CASE.mkdir(exist_ok=False)
TOOL=BASE/'release/tools/asusfan'
samples=[];started=False;failure=None;original=None;observed_at=None
def invoke(*args):
    p=subprocess.run([str(TOOL),*args],capture_output=True,text=True)
    s=json.loads(p.stdout)
    samples.append({'elapsed':time.monotonic()-begin,'command':list(args),'exit':p.returncode,'state':s})
    (CASE/'samples.json').write_text(json.dumps(samples,ensure_ascii=False,indent=2)+'\n')
    if p.returncode:raise RuntimeError(p.stderr or s.get('LastResult'))
    return s
begin=time.monotonic()
try:
    s=invoke('status')
    if not s.get('FirmwareMatched') or not s.get('ProfileValid') or s.get('LeaseActive') or s.get('RecoveryRequired'):
        raise RuntimeError('Baseline is not suitable.')
    if s.get('ECReportedCPUTemperatureC',0)>=95:raise RuntimeError('Temperature stop condition.')
    original=s['CurrentMode']
    if original==2:raise RuntimeError('Already performance; test not applicable.')
    started=True
    s=invoke('boost','30')
    if s.get('CurrentMode')!=2 or not s.get('LeaseActive'):raise RuntimeError('Boost was not confirmed.')
    command_exit=time.monotonic()
    while time.monotonic()-command_exit<38:
        time.sleep(1)
        s=invoke('snapshot') # This path never calls IORegistryEntrySetCFProperties.
        if s.get('RecoveryRequired'):raise RuntimeError('Recovery required.')
        if not s.get('LeaseActive'):
            if s.get('CurrentMode')!=original:raise RuntimeError('Unexpected final mode.')
            observed_at=time.monotonic()-command_exit
            if observed_at<28:raise RuntimeError('Unexpectedly early change.')
            break
    else:raise RuntimeError('Expiry not observed without a refresh command.')
except Exception as e:failure=str(e)
finally:
    if started:
        try:
            last=invoke('snapshot')
            if last.get('LeaseActive'):
                last=invoke('restore')
                failure=(failure+'; ' if failure else '')+'Explicit recovery was needed.'
        except Exception as e:failure=(failure+'; ' if failure else '')+str(e)
    result={'passed':failure is None,'failure':failure,'original_mode':original,
            'automatic_restore_observed_seconds_after_command_exit':observed_at,
            'only_cached_reads_between_boost_exit_and_restoration':True,
            'sample_count':len(samples),'hardware_write_started':started}
    (CASE/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
if failure:raise SystemExit(1)
