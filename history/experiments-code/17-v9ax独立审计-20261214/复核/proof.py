from offline import *
import re,hashlib,plistlib,copy
from unittest.mock import patch
import run_v9ax_post_reboot_native as n
b=c/'deploy/backups';src=c/'evidence/post-reboot-native'
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
m=read(c/'manifest.json'); live=read(e/'verify-in.json');apply=read(next(b.parent.glob('apply-live-*.json')))
snap=Path(apply['snapshot_before']);meta=read(snap/'snapshot.json')
print('pointer',read(b/'last-known-good.json')['snapshot']==str(snap),read(b/'tx-journal.json')['state'],meta['active_kext_sha256'])
for name,v in m['userland'].items():
 dest=Path('/')/v['dst_rel'];old=snap/'files'/v['dst_rel']
 assert sha(base/v['src'])==sha(dest)==v['sha256']==apply['userland'][name]
 assert sha(old)==v['v9aw_sha256']
 d.verify_codesign(dest)
 print(name,sha(dest),'old same',sha(dest)==sha(old))
k=m['kernel'];kext=base/k['path']
for p in [Path('/')/d.MTL_BUNDLE_REL,snap/'files'/d.MTL_BUNDLE_REL,kext]:d.verify_codesign(p,deep=True)
assert sha(kext/'Contents/MacOS/NootedGreen')==k['sha256']==meta['active_kext_sha256']
cfg=snap/'EFI/OC/config.plist'
assert sha(cfg)==apply['before_config_sha256']
new=d.update_oc_plist_for_kext(cfg.read_bytes(),k['name'],'ASUS K3502ZA v9ax full-fix')
assert hashlib.sha256(new).hexdigest()==apply['after_config_sha256']
a,z=plistlib.loads(cfg.read_bytes()),plistlib.loads(new)
for obj in [a,z]:
 for row in obj['Kernel']['Add']:
  if row['BundlePath']==k['name']:row.pop('Comment',None)
print('config matches excluding comment',a==z,'kext files in list',sum('/Kexts/' in x for x in (c/'SHA256SUMS.txt').read_text().splitlines()))
print('v9ax report links')
links=re.findall(r'\]\(file://([^)]+)\)',next(c.glob('*.md')).read_text())
print(len(links),[Path(x).name for x in links if not Path(x.split('#')[0]).exists()])
for j in ('01-before','06-after-verdict','07-post-sleep-verify'):
 x=read(src/(j+'.json'));q=x.get('verdict',x.get('snapshot'))
 print(j,q['boot_session'],q.get('boot_sec'),q.get('wake_epoch'),q.get('graphics_status'),q.get('checks'),q.get('reports_summary'))
 if 'safety_delta' in q:assert len(q['safety_delta'])==9 and not any(z[a] for z in q['safety_delta'].values() for a in ('before','after','delta'))
print('isolated verdict checks')
snap0=read(src/'01-before.json')['snapshot']
for label in ['control','install_fail','before_fail','no_reports','before_unknown','prior_report','empty_suite','other_session','subtests_failed','cadence_failed']:
 with tempfile.TemporaryDirectory() as tmp:
  folder=Path(tmp)
  for p in src.glob('0[1-5]-*.json'):shutil.copyfile(p,folder/p.name)
  def change(prefix,fn):
   p=next(folder.glob(prefix+'*.json'));x=read(p);fn(x);p.write_text(json.dumps(x))
  after=copy.deepcopy(snap0)
  inst=copy.deepcopy(live)
  if label=='install_fail':inst['install_status']='FAIL'
  if label=='before_fail':change('01-before',lambda x:x['snapshot'].update(runtime_status='FAIL'))
  if label=='no_reports':after.pop('reports')
  if label=='before_unknown':change('01-before',lambda x:x['snapshot']['reports'].update(unverified=[{'file':'unresolved'}]))
  if label=='prior_report':change('01-before',lambda x:x['snapshot']['reports'].update(dedup_current_boot=[{'file':'earlier'}]))
  if label=='empty_suite':change('03-',lambda x:x['p105_suite_v2'].update(total_cases=0,passed_cases=0,cases=[],segments={}))
  if label=='other_session':change('02-',lambda x:x.update(boot_session='OTHER_SESSION'))
  if label=='subtests_failed':change('03-',lambda x:x.update(rate1080_v3={'rc':1},v2_qp={'rc':1},storm_ab={}))
  if label=='cadence_failed':change('05-',lambda x:x.update(pass_valid_95='0/13',pass_expected_95='0/13'))
  n.EV_NATIVE=folder
  with patch.object(n.verifier,'capture_live_snapshot',return_value=after),patch.object(d,'cmd_verify_post_reboot',return_value=inst),patch.object(n.full_suite,'check_historical_zero_drift',return_value={'unexpected_failures':[]}),patch.object(n,'sample_desktop',return_value={}),patch.object(n.sp,'run',return_value=type('P',(),{'stdout':''})):
   n.stage_finalize()
  q=read(folder/'06-after-verdict.json')['verdict']
  print(label,q['delta_status'],q['install_status'],q['graphics_status'])
