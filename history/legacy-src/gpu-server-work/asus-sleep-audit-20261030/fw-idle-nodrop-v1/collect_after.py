#!/usr/bin/env python3
"""Preserve completed user acquisition. Live operations are read-only."""
import datetime
import hashlib
import json
import plistlib
import re
import shutil
import subprocess
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
case = Path((ROOT/'active-pair.txt').read_text().strip())
out = case/('after-'+datetime.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S'))
out.mkdir()
statuses = {}
def run(name, argv, timeout=35):
    try:
        p = subprocess.run(argv, capture_output=True, timeout=timeout)
        stdout, stderr, code = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired as e:
        stdout, stderr, code = e.stdout or b'', e.stderr or b'', 'timeout'
    (out/(name+'.txt')).write_bytes(stdout)
    (out/(name+'.stderr.txt')).write_bytes(stderr)
    statuses[name] = {'returncode':code, 'argv':argv}
    return stdout
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def manifest(folder):
    return {str(p.relative_to(folder)):sha(p) for p in folder.rglob('*') if p.is_file()}

run('dmesg-early',['/usr/bin/sudo','-n','/sbin/dmesg'])
run('system',['/usr/sbin/sysctl','kern.bootsessionuuid','kern.boottime','kern.uuid','kern.bootargs'])
run('loaded',['/usr/bin/kmutil','showloaded','--list-only'])
info = plistlib.loads(run('partition',['/usr/sbin/diskutil','info','-plist','44850DE5-5A93-43B2-AAC9-C455AF6047E4']))
assert info['DiskUUID']=='44850DE5-5A93-43B2-AAC9-C455AF6047E4' and info['BusProtocol']=='USB'
efi = Path(info['MountPoint'])/'EFI'
rtc = efi.parent/'ASUS-RTC-PROTOCOL-READ-v1.bin'
rtc_hash = sha(rtc)
shutil.copyfile(rtc,out/rtc.name)
assert rtc_hash == sha(rtc) == sha(out/rtc.name)
(out/'rtc-copy-verification.json').write_text(json.dumps({'source':str(rtc),'sha256':rtc_hash,'mtime':rtc.stat().st_mtime,'verified':True},indent=2)+'\n')
run('rtc-decoded',['/usr/bin/python3',str(ROOT.parent/'rtc-protocol-reader-v1/decode.py'),str(out/rtc.name)])
src = efi/'ASUS-SleepCapture/CAP-FAILURE'
before = manifest(src)
assert before and (src/'COMPLETE.txt').is_file()
shutil.copytree(src,out/'CAP-FAILURE',copy_function=shutil.copyfile)
assert before==manifest(src)==manifest(out/'CAP-FAILURE')
(out/'copy-verification.json').write_text(json.dumps({'source':str(src),'verified':True,'manifest':before},indent=2)+'\n')
run('decoder',['/usr/bin/python3',str(ROOT.parent/'preboot-capture-v1/decode_capture.py'),str(out/'CAP-FAILURE'),'--output',str(out/'decoded')])
expected = json.loads((ROOT/'export-verification.json').read_text())['candidate_manifest']
changed = [p for p,h in expected.items() if not (efi/p).is_file() or sha(efi/p)!=h]
(out/'efi-verification.json').write_text(json.dumps({'checked_files':len(expected),'changed_or_missing':changed,'unlisted_files':[p for p in manifest(efi) if p not in expected]},indent=2)+'\n')
for mode in ['log','custom','batt','assertions','sched']:
    run('pmset-'+mode,['/usr/bin/pmset','-g',mode])
raw = run('ioreg-root',['/usr/sbin/ioreg','-rd1','-c','IORegistryEntry','-l']).decode(errors='replace')
selected = {}
for key in ['asus-bcs-build','asus-bcs-legacy-route','asus-sleepdiag-nvramfix-state','asus-d13tc2-state','asus-ui-timeout-installed','asus-ui-timeout-build']:
    m = re.search('"'+key+'" = ([^\n]+)',raw)
    selected[key] = m[1] if m else 'missing'
(out/'runtime-selected.json').write_text(json.dumps(selected,indent=2)+'\n')
prior = {r['path']:r for r in json.loads((case/'reports-before.json').read_text())}
reports=[]
(out/'reports').mkdir()
for base in [Path('/Library/Logs/DiagnosticReports'),Path.home()/'Library/Logs/DiagnosticReports']:
    for p in base.rglob('*'):
        if not p.is_file() or not (p.suffix in ['.diag','.panic','.gpuRestart'] or p.name=='.contents.panic'):
            continue
        row={'path':str(p),'bytes':p.stat().st_size,'mtime':p.stat().st_mtime,'sha256':sha(p)}
        row['new_or_changed']=str(p) not in prior or prior[str(p)]['sha256']!=row['sha256']
        if row['new_or_changed']:
            target=out/'reports'/(hashlib.sha256(str(p).encode()).hexdigest()[:8]+'-'+p.name)
            shutil.copy2(p,target)
            row['saved_as']=target.name
        reports.append(row)
(out/'reports-index.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2)+'\n')
run('sleep-window-log',['/usr/bin/log','show','--start','2026-10-31 21:20:00','--style','compact','--predicate','(process == "kernel" OR process == "powerd") AND (eventMessage CONTAINS[c] "sleep" OR eventMessage CONTAINS[c] "wake" OR eventMessage CONTAINS[c] "panic" OR eventMessage CONTAINS[c] "failure" OR eventMessage CONTAINS[c] "ASUS")'],45)
(out/'collection-status.json').write_text(json.dumps(statuses,indent=2)+'\n')
(case/'latest-after.txt').write_text(str(out)+'\n')
print(json.dumps({'out':str(out),'runtime':selected,'efi_changes':changed,'new_reports':[r['path'] for r in reports if r['new_or_changed']],'failed_commands':{k:v['returncode'] for k,v in statuses.items() if v['returncode']!=0}},ensure_ascii=False,indent=2))
