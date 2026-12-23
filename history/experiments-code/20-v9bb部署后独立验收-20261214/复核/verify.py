from pathlib import Path
import re,hashlib,sys,json,plistlib,csv
from fractions import Fraction
o=Path(__file__).resolve().parents[1];e=o/'证据';base=o.parent/'07-增量诊断'
a=next(base.glob('20261214-v9bb-审计*'));r=next(base.glob('20261214-v9bb-重启*'))/'evidence'
sys.path.insert(0,str(a/'deploy'))
import deploy_v9bb as d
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
new=d.update_oc_plist_for_kext((oc/'config.plist').read_bytes(),d.KEXT_CANDIDATE_NAME,'ASUS K3502ZA v9bb full-fix')
check('new config reconstructed',not g['boot_args_changed'] and hashlib.sha256(new).hexdigest()==g['after_config_sha256'])
check('new kext',g['active_kext_sha256']==d.KEXT_CANDIDATE_SHA256==load(e/'verify_v9bb_host.json')['sha256'])
v=load(r/'post_reboot_v9bb.json')
for q in [v['before_verify'],v['after_verify'],load(e/'start.json'),load(e/'end.json')]:
 rt=q['runtime_details'];ins=q['install_details']
 check('native verification',rt['boot_session']==v['boot_session'] and rt['loaded_uuid']==d.EXPECTED_MODULE_UUID and rt['build_tag']=='v9bb-fwclamp-wareason-801split' and len(ins)==6 and all(t['actual']==t['expected'] for t in ins.values()) and not rt['reports']['dedup_current_boot'] and len(rt['zero_counters'])>=10 and not any(rt['zero_counters'].values()))
print('changed',[Path(k).name for k,t in snap['files'].items() if t['sha256']!=ins[Path(k).name]['actual']])
raw=(r/'post_reboot_v9bb.log').read_text()
windows=[dict(re.findall(r'(\w+)=(\d+)',l)) for l in raw.splitlines() if l.startswith('window ')]
check('windows',len(windows)==len({(x['round'],x['N'],x['idx']) for x in windows})==105 and all(int(x['drains'])>=16 and x['failed']==x['px']=='0' for x in windows))
print('throttle windows',sum(int(x['dep_throttle'])>0 for x in windows))
for name in ['av1-1080p-8bit','av1-4k-10bit']:
 section=raw.split('=== video:'+name)[1].split('\n=== ')[0]
 frames=re.findall(r'frame_sha256 pts=(-?\d+/\d+) ([a-f0-9]{64})',section)
 hashes=[h for t,h in sorted((Fraction(t),h) for t,h in frames)]
 ref=[ln.split()[-1] for ln in next(base.glob('20261201-AV1*/05-*/samples/'+name+'.software.framehash')).read_text().splitlines() if ln.startswith('0,')]
 check(name+' '+str(len(hashes)),hashes==ref and len(set(Fraction(t) for t,h in frames))==len(ref)>0 and 'using_hw=yes' in section)
ex=v['part_a_extra_v9bb']
g4=ex['p104_gen_workload_v3'];mm=g4['metrics']
check('4q',g4['ok'] and 'boot='+v['boot_session']+' ' in g4['stdout'] and g4['stdout'].strip() in raw and mm['bg_draws']==4*180*4 and mm['cb_checked']==mm['fg_frames']+2880 and mm['fg_frames']>0 and mm['boot_matched']==mm['kernel_clean']==mm['counters_valid']==1 and mm['errors']==0)
sync=ex['p203_sync_recovery'];m=sync['metrics']
check('sync',sync['ok'] and sync['stdout'].strip() in raw and m['baseline_normal_ok']>=12 and m['cooldown_noncrit_throt']>0 and m['cooldown_crit_bypass']>=20 and m['recovery_normal_ok']>0 and not any(m[k] for k in ['px_err','cb_err','sync_failed','recovery_noncrit_throt']))
for row in v['part_b_native_cadence']['rounds'][1:]:
 seg=raw.split('=== '+row['tag']+' ===')[1].split('\n=== ')[0]
 start=re.search(r'WORKER_START .*iters=2200 threads=65536 .*wall=([0-9.]+)',seg)
 end=re.search(r'WORKER_END .*batches=(\d+) errors=0 .*wall=([0-9.]+)',seg)
 check(row['tag'],float(start[1])<=row['probe_wall_start'] and float(end[2])>=row['probe_wall_end'] and int(end[1])==row['worker_batches'])
 lines=list(csv.DictReader((r/row['worker_csv']).open()))
 t=[float(x['done_wall_s']) for x in lines if row['probe_wall_start']<=float(x['done_wall_s'])<=row['probe_wall_end']]
 print('max completion gap inside probe',round(max((b-a)*1000 for a,b in zip(t,t[1:])),2))
