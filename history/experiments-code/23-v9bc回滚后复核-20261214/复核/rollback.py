from pathlib import Path
import hashlib, json, plistlib,datetime
o=Path(__file__).resolve().parents[1];e=o/'证据';base=o.parent/'07-增量诊断'
a=next(base.glob('20261214-v9bc-审计*'));b=next(base.glob('20261214-v9bd-WA*'));bak=b/'deploy/backups'
def get(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(q,s):
 if not q:raise ValueError(s)
 print(s,'OK')
tx=get(bak/'tx-journal.json')
bc=get(next(a.glob('deploy/apply-live*.json')));bd=get(next(b.glob('deploy/apply-live*.json')))
pre=Path(tx['pre_snapshot']);target=Path(tx['target_snapshot'])
need(tx['action']=='restore_from_snapshot' and tx['state']=='COMMITTED' and target==Path(bd['snapshot_before'])==Path(get(bak/'last-known-good.json')['snapshot']),'restore')
prev=next((bak/'tx-history').glob('tx-20261214-203334*.json'))
need(sha(prev)==next(l.split()[0] for l in (b/'POST_DEPLOY_SHA256SUMS.txt').read_text().splitlines() if l.endswith('tx-journal.json')) and get(prev)['state']=='COMMITTED','previous journal archived')
need(bd['before_config_sha256']==bc['after_config_sha256'] and bc['userland']==bd['userland'],'same libraries')
start=get(e/'start.json');rt=start['runtime_details']
need(datetime.datetime.fromtimestamp(rt['boot_sec'])>datetime.datetime.fromisoformat(tx['finished_at']) and rt['boot_session']!=get(next(o.parent.glob('22-v9bd*'))/'post-reboot-verify.json')['boot_session'],'new boot')
for s,x in [(pre,bd),(target,bc)]:
 m=get(s/'snapshot.json')
 oc=s/'EFI/OC'
 need(m['complete'] and m['active_kext']==x['active_kext'] and sha(oc/'config.plist')==x['after_config_sha256']==m['config_plist_sha256'] and sha(oc/'Kexts'/m['active_kext']/'Contents/MacOS/NootedGreen')==m['active_kext_sha256']==x['active_kext_sha256'],m['active_kext'])
 need(len(m['files'])==6 and all(sha(s/'files'/k)==t['sha256']==x['userland'][Path(k).name]==start['install_details'][Path(k).name]['actual'] for k,t in m['files'].items()),'six libraries')
def args(s):return {k:v.get('boot-args') for k,v in plistlib.loads((s/'EFI/OC/config.plist').read_bytes())['NVRAM']['Add'].items() if 'boot-args' in v}
need(args(pre) and args(pre)==args(target),'boot args match')
efi=(e/'efi_readonly.log').read_text()
need("enabled ['"+bc['active_kext']+"']" in efi and bc['after_config_sha256'] in efi and bc['active_kext_sha256'] in efi and 'plist_matches_candidate True' in efi and 'unmounted True' in efi,'EFI matches target and unmounted')
(e/'rollback.json').write_text(json.dumps(dict(transaction=tx,previous_journal_hash=sha(prev),previous_kernel=bd['active_kext'],restored_kernel=bc['active_kext'],config_sha256=bc['after_config_sha256'],kernel_sha256=bc['active_kext_sha256'],userland=bc['userland'],boot_args_equal=True,efi_readonly_unmounted=True),indent=2,ensure_ascii=False)+'\n')
