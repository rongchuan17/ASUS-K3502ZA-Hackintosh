from pathlib import Path
import re,hashlib,sys,json,plistlib,csv
from fractions import Fraction
o=Path(__file__).resolve().parents[1];e=o/'证据';base=o.parent/'07-增量诊断'
a=next(base.glob('20261214-v9bc-审计*'));r=next(base.glob('20261214-v9bc-重启*'))/'evidence'
sys.path.insert(0,str(a/'deploy'))
import deploy_v9bc as d
def load(f):return json.loads(f.read_text())
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def check(label,ok):
 print(label,ok)
 if not ok:raise ValueError(label)
b=a/'deploy/backups'
g=load(next(a.glob('deploy/apply-live*.json')))
m=load(b/'last-known-good.json');s=Path(m['snapshot']);snap=load(s/'snapshot.json')
check('transaction and pointer',load(b/'tx-journal.json')['state']=='COMMITTED' and g['snapshot_before']==str(s) and snap['complete'] and m['known_good_reason']=='consistent v9ba')
oc=s/'EFI/OC'
check('backup kext',sha(oc/'Kexts'/snap['active_kext']/'Contents/MacOS/NootedGreen')==snap['active_kext_sha256']==d.KEXT_V9BA_SHA256)
for name,h in snap['files'].items():check(Path(name).name,sha(s/'files'/name)==h['sha256'])
check('backup plist',sha(oc/'config.plist')==snap['config_plist_sha256']==g['before_config_sha256'])
new=d.update_oc_plist_for_kext((oc/'config.plist').read_bytes(),d.KEXT_CANDIDATE_NAME,'ASUS K3502ZA v9bc full-fix')
check('new config reconstructed',not g['boot_args_changed'] and hashlib.sha256(new).hexdigest()==g['after_config_sha256'])
check('new kext',g['active_kext_sha256']==d.KEXT_CANDIDATE_SHA256==load(e/'verify_v9bc_host.json')['sha256'])
v=load(r/'post_reboot_v9bc.json')
for q in [v['before_verify'],v['after_verify'],load(e/'start.json'),load(e/'end.json')]:
 rt=q['runtime_details'];ins=q['install_details']
 check('native verification',rt['boot_session']==v['boot_session'] and rt['loaded_uuid']==d.EXPECTED_MODULE_UUID and rt['build_tag']=='v9bc-vdboxwa-postcb-ambdiag' and len(ins)==6 and all(t['actual']==t['expected'] for t in ins.values()) and not rt['reports']['dedup_current_boot'] and len(rt['zero_counters'])>=10 and not any(rt['zero_counters'].values()))
print('changed',[Path(k).name for k,t in snap['files'].items() if t['sha256']!=ins[Path(k).name]['actual']])
