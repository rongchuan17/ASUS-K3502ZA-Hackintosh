#!/usr/bin/env python3
"""Prepare the user-authorized single clean acquisition repeat; no power actions."""
from pathlib import Path
from zoneinfo import ZoneInfo
import datetime
import hashlib
import json
import plistlib
import re
import subprocess

ROOT = Path(__file__).resolve().parent
PREVIOUS = Path((ROOT/'active-case.txt').read_text().strip())
case = ROOT/'cases'/('sleep-clean-'+datetime.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S'))
case.mkdir(parents=True)
statuses = {}

def run(name, args):
    p = subprocess.run(args, capture_output=True, timeout=35)
    (case/(name+'.txt')).write_bytes(p.stdout)
    (case/(name+'.stderr.txt')).write_bytes(p.stderr)
    statuses[name] = p.returncode
    return p.stdout.decode(errors='replace')

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

run('dmesg-early', ['/usr/bin/sudo','-n','/sbin/dmesg'])
system = run('system', ['/usr/sbin/sysctl','kern.bootsessionuuid','kern.boottime','kern.uuid','kern.bootargs'])
loaded = run('loaded', ['/usr/bin/kmutil','showloaded','--list-only'])
for mode in ['custom','assertions','batt','sched']:
    run('pmset-'+mode, ['/usr/bin/pmset','-g',mode])
info = plistlib.loads(run('partition', ['/usr/sbin/diskutil','info','-plist','44850DE5-5A93-43B2-AAC9-C455AF6047E4']).encode())
assert info['DiskUUID']=='44850DE5-5A93-43B2-AAC9-C455AF6047E4' and info['BusProtocol']=='USB'
efi = Path(info['MountPoint'])/'EFI'
assert not (efi/'ASUS-SleepCapture/CAP-FAILURE').exists(), 'Failure output exists; stop'
archive = json.loads((PREVIOUS/'previous-capture-archived-for-clean-repeat.json').read_text())
archive_relative = str(Path(archive['archive_path']).relative_to(efi))
allowed_data = ['ASUS-SleepCapture/CAP-PRECHECK/', archive_relative+'/']
actual = {str(p.relative_to(efi)): sha(p) for p in efi.rglob('*')
          if p.is_file() and not any(str(p.relative_to(efi)).startswith(prefix) for prefix in allowed_data)}
expected = json.loads((ROOT/'export/ASUS-K3502ZA-PrebootCapture-v1/verification.json').read_text())['candidate_manifest']
assert actual==expected, 'EFI differs from reviewed candidate outside known capture data'
(case/'efi-manifest.json').write_text(json.dumps(actual, indent=2)+'\n')
config = plistlib.loads((efi/'OC/config.plist').read_bytes())
args = next(x.partition(':')[2].strip() for x in system.splitlines() if x.startswith('kern.bootargs:'))
assert args.split()==config['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args'].split()
assert '-ngreenasusbcslegacy' in args.split() and '-ngreenasusbcsorder' not in args.split()
assert 'FDC78ED0-A570-377B-ABE7-4048557E38ED' in loaded
assert "'AC Power'" in (case/'pmset-batt.txt').read_text(), 'AC power required'
assertions = (case/'pmset-assertions.txt').read_text()
assert assertions.partition('System sleep preventers:')[2].strip() in ['', 'None','-None-']
text = run('ioreg-root', ['/usr/sbin/ioreg','-rd1','-c','IORegistryEntry','-l'])
selected = {}
for key in ['asus-bcs-build','asus-bcs-legacy-route','asus-sleepdiag-nvramfix-state','asus-d13tc2-state']:
    m = re.search('"'+key+'" = ([^\n]+)',text)
    selected[key] = m[1] if m else 'missing'
assert selected['asus-bcs-legacy-route']=='Yes' and selected['asus-sleepdiag-nvramfix-state']=='"applied"' and selected['asus-d13tc2-state']=='"applied-21-sites"'
run('accelerator', ['/usr/sbin/ioreg','-r','-c','IntelAccelerator','-l'])
# Inventory reports already present before this attempt, so they cannot be
# misattributed to the later sleep attempt.
reports = []
for p in Path('/Library/Logs/DiagnosticReports').rglob('*'):
    if p.is_file() and (p.suffix in ['.panic','.gpuRestart','.diag'] or p.name=='.contents.panic'):
        reports.append({'path':str(p),'bytes':p.stat().st_size,'mtime':p.stat().st_mtime,'sha256':sha(p)})
(case/'reports-before.json').write_text(json.dumps(reports, ensure_ascii=False, indent=2)+'\n')
existing_gpu = sorted([x for x in reports if x['path'].endswith('.gpuRestart')],key=lambda x:x['mtime'],reverse=True)[:3]
boot = next(x.partition(':')[2].strip() for x in system.splitlines() if x.startswith('kern.bootsessionuuid:'))
marker = datetime.datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
run('time-marker', ['/usr/bin/logger','-t','ASUS-SLEEP-TEST',case.name+' preflight-ready boot='+boot+' local='+marker+' clean-failure-to-UEFI repeat; user initiates one sleep'])
state = {'case':case.name,'state':'preflight_passed_waiting_for_user_manual_sleep',
 'authorized_single_attempt':True,'authorized_by':'user 重新采集 after confirmed intervening Windows boot',
 'marker_local':marker,'boot_session_before':boot,'ng_uuid':'FDC78ED0-A570-377B-ABE7-4048557E38ED',
 'config_sha256':sha(efi/'OC/config.plist'),'ng_sha256':sha(efi/'OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'),
 'BCSv9_preserved':True,'power_source':'AC','runtime_selected':selected,'collection_status':statuses,
 'previous_case':str(PREVIOUS),'previous_capture_archive':archive['archive_path'],
 'failure_capture_before_exists':False,'existing_gpu_reports_before_test':existing_gpu,
 'comparison_limitation':'This is an acquisition-order correction, not a strict causal Windows/no-Windows experiment; different runtime/reset history is recorded, not attributed to sleep.',
 'protocol':'One manual sleep; no input 90s; one short wake attempt only if no restart, observe <=60s. On restart/recovery go directly to the UEFI tool, run capture-failure.nsh before ANY OS. No automatic repeat.',
 'assistant_power_actions':[]}
(case/'test.json').write_text(json.dumps(state, ensure_ascii=False, indent=2)+'\n')
(ROOT/'active-case.txt').write_text(str(case)+'\n')
status_path = ROOT.parent/'current-status.json'
global_state = json.loads(status_path.read_text())
global_state.update({'active_case':str(case),'sleep_test_authorized':True,'single_attempt_authorization':True,
 'state':'clean-repeat preflight passed; user manual sleep pending',
 'next':'User performs one agreed sleep attempt; failure-to-UEFI sequence must not include Windows or macOS.'})
status_path.write_text(json.dumps(global_state, ensure_ascii=False, indent=2)+'\n')
print(json.dumps({'case':str(case),'marker':marker,'boot_session':boot,'preflight':'passed',
 'runtime':selected,'dmesg_status':statuses['dmesg-early'],'existing_gpu_reports_before_test':[x['path'] for x in existing_gpu]},ensure_ascii=False,indent=2))
