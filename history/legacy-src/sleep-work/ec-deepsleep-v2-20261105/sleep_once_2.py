"""One explicitly authorized sleep attempt; write-ahead record prevents retries."""
from pathlib import Path
import datetime,json,plistlib,subprocess,os
R=Path(__file__).resolve().parent
path=R/'sleep-test-2.json'
assert not path.exists(),'Attempt already recorded; do not repeat automatically'
def run(cmd):return subprocess.run(cmd,capture_output=True,check=True,timeout=30).stdout
boot=run(['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).decode().strip()
qpath=Path((R/'latest-boot-check.txt').read_text().strip())/'summary.json';q=json.loads(qpath.read_text())
assert q['ordinary_boot_qualified'] and q['daily_functions_user_confirmed'] and q['boot_uuid']==boot,'Requalification required'
root=plistlib.loads(run(['/usr/sbin/ioreg','-a','-l','-p','IOService','-d','1']))
if isinstance(root,list):root=root[0]
assert root.get('asus-ec-deepsleep-state')=='applied'
loaded=run(['/usr/bin/kmutil','showloaded','--list-only']).decode()
assert any('com.StezzaPilot.NootedGreen' in x and '2CF51524-B4B7-36F2-87D3-7B5E99C7AD75' in x for x in loaded.splitlines())
power=run(['/usr/bin/pmset','-g','custom']).decode();assert any(x.split()==['hibernatemode','3'] for x in power.splitlines())
record={'user_authorized_one_sleep':True,'controlled_retest':True,'observation_plan':'90s hands off, keyboard once, 10s, power button once if needed; no OS switch or extra restart before evidence capture','boot_uuid_before':boot,'patch_state_before':root.get('asus-ec-deepsleep-state'),'daily_functions_confirmed':True,'power_before':power,'requested_at':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'command':['/usr/bin/pmset','sleepnow'],'phase':'request_about_to_be_issued','automatic_retry_allowed':False}
def save():
 with path.open('w') as f:json.dump(record,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
# The file is created exclusively before the power command; never retry an interrupted attempt.
with path.open('x') as f:json.dump(record,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
p=subprocess.run(['/usr/bin/pmset','sleepnow'],capture_output=True,text=True,timeout=30)
record.update(command_returncode=p.returncode,stdout=p.stdout,stderr=p.stderr,phase='request_command_returned_outcome_unconfirmed');save()
print(json.dumps({k:record[k] for k in ['boot_uuid_before','requested_at','phase','command_returncode','stdout','stderr']},ensure_ascii=False,indent=2),flush=True)
