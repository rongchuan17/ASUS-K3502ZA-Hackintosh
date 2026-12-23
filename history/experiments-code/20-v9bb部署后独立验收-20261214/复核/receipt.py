from pathlib import Path
import datetime,json,sys,csv,hashlib,subprocess as sp,statistics as st
o=Path(__file__).resolve().parents[1];e=o/'证据';base=o.parent/'07-增量诊断'
a=next(base.glob('20261214-v9bb-审计*'));r=next(base.glob('20261214-v9bb-重启*'))/'evidence'
def get(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def clean(d):return {k:v for k,v in d.items() if k!='evaluated_at'}
def chk(b):
 if not b:raise ValueError('inconsistent receipt')
v=get(e/'复测/combined.json');w=get(r/'post_reboot_v9bb.json');g=get(next(a.glob('deploy/apply-live-*.json')))
chk(v['provenance']['stage_A_sha256']==sha(r/'post_reboot_v9bb.json') and all(v[k]==w[k] for k in ['boot_session','part_a_native_regression','part_a_extra_v9bb']))
chk(v['boot_session']==get(e/'end.json')['runtime_details']['boot_session'])
for n,p in [('bb1',r/'post_reboot_v9bb.json'),('bb2',e/'复测/combined.json')]:
 proc=sp.run([sys.executable,'-BO',a/'deploy/verify_v9bb_strict.py','--audit-archive',p],capture_output=True,text=True)
 z=json.loads(proc.stdout)
 chk(proc.returncode==1 and clean(z)==clean(get(e/(n+'-verdict.json'))))
 chk(all(z[x]=='PASS' for x in ['install_verdict','native_functional_verdict','extra_functional_verdict','runtime_health_verdict']) and not z['overall_passed'] and z['heavy_rounds_passed']=='0/3')
 chk(not any(x['issues'] for x in z['round_reports']))
 (e/(n+'-opt.json')).write_text(proc.stdout)
print('Original and retest verdicts match under -O')
efi=(e/'efi_readonly.log').read_text()
chk(all(x in efi for x in [g['active_kext_sha256'],g['after_config_sha256'],'config_matches_receipt True','kext_matches_receipt True','plist_matches_candidate True','unmounted True',"enabled ['NootedGreenK3502ZAV9bbFullFix.kext']"]))
boot=v['after_verify']['runtime_details'];s=boot['reports']
chk(not s['dedup_current_boot'] and not any(boot['zero_counters'].values()))
hist=[h for h in s['historical'] if '181832' in h['file']]
print('pre-deployment reset',[(x['event_time_str'],x.get('signature')) for x in hist])
old=next(base.glob('20261214-v9ba-重启*'))/'evidence'
report=dict(schema='K3502ZA-v9bb-independent-receipt-1',issued_at=datetime.datetime.now().astimezone().isoformat(),verdict='FAIL_PERFORMANCE',overall_passed=False,boot_session=v['boot_session'],deployed_at=g['applied_at'],build=boot['build_tag'],module_uuid=boot['loaded_uuid'],install=v['after_verify']['install_status'],efi={'status':'PASS','target':'disk0s10','readonly':True,'unmounted':True,'details':efi.splitlines()},rollback_snapshot='v9ba verified offline',runtime=boot['runtime_status'],zero_counters=boot['zero_counters'],current_reports=s['dedup_current_boot'],functional=w['part_a_native_regression'],extra=w['part_a_extra_v9bb'],manual={'sleep_wake':'PASS_USER_REPORTED','shutdown_cold_start':'PASS_USER_REPORTED','time_available':False},automated_sleep=v['after_verify']['sleep_status'],automated_shutdown=v['after_verify']['shutdown_status'],stage_A_source=v['provenance'],original=get(e/'bb1-verdict.json'),retest=get(e/'bb2-verdict.json'),notes=['Original CLI EFI verdict reflects an unmounted volume. See separate direct EFI check.','Prior stage A retained on the same boot. Only stage B was rerun.','Manual reports have no event timestamps.'])
(o/'post-reboot-verify.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
inputs=sorted(set(list(r.rglob('*'))+list(r.parent.glob('*.py'))+list(old.glob('*.csv'))+list(old.glob('post*.json'))+[a/'SHA256SUMS.txt',a/'POST_DEPLOY_SHA256SUMS.txt']))
(e/'sources.sha256').write_text(''.join(sha(p)+'  '+str(p.relative_to(o.parent))+'\n' for p in inputs if p.is_file()))
for name,p in [('original',r/'post_reboot_v9bb.log'),('retest',e/'复测/combined.log')]:
 print(name,sha(p))
print(report['verdict'])
