from pathlib import Path
import csv,json,datetime,hashlib,re
o=Path(__file__).resolve().parents[1];e=o/'证据';base=o.parent/'07-增量诊断'
a=next(base.glob('20261214-v9bc-审计*'));r=next(base.glob('20261214-v9bc-重启*'))
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(q,msg):
 if not q:raise ValueError(msg)
def num(t):
 if t=='':return None
 if t in ['True','False']:return t=='True'
 try:return float(t) if '.' in t else int(t)
 except ValueError:return t
rows=[{k:num(t) for k,t in row.items()} for row in csv.DictReader((e/'frames.csv').open())]
final=read(e/'final.json');rt=final['runtime_details'];boot=rt['boot_session']
wa={k:v for k,v in final['ioreg'].items() if k.startswith('xe-wa-boot-')}
gate=read(e/'gates.json')
need(all(v['same'] for v in gate['replay'].values()),'gates')
need((e/'history.log').read_bytes()==(e/'history-after.log').read_bytes(),'history')
audit=read(e/'verify_v9bc_host.json');apply=read(next((a/'deploy').glob('apply-live*.json')))
efi=(e/'efi_readonly.log').read_text()
need('unmounted True' in efi and 'plist_matches_candidate True' in efi and apply['after_config_sha256'] in efi and audit['sha256'] in efi,'efi')
need(len(audit['host_test_suites_passed'])==14 and audit['status']=='PASS' and read(e/'test_deploy_v9bc.json')['passed_count']==9 and all(read(e/('tests-'+m+'.json'))['all_passed'] for m in ['normal','opt']),'offline')
need('changed' in (e/'verify.log').read_text() and 'False' not in (e/'verify.log').read_text(),'transaction')
snaps=[read(e/(k+'.json')) for k in ('start','end','before-extra','after-extra','final')]
batches={};seen=set()
expected='res_r15_5rounds_105w test_p202_resource_sync test_v410_sync_edges test_v411_resources_extended test_v411_clear_extended test_v24_mipmap_full guard49 edges managed test_hdr10_xq_syphon_v46 depth:D32-65 depth:D32S8-65 depth:D32-load depth:D32S8-split stencil:d32s8 stencil:split stencil:post video:av1-1080p-8bit video:av1-4k-10bit'.split()
for name,j in [('first',r/'evidence-run1-missing-stats-path'),('latest',r/'evidence')]:
 p=j/'post_reboot_v9bc.json';v=read(p);ar=v['part_a_native_regression'];extra=v['part_a_extra_v9bc']
 need(v['boot_session']==boot and v['pre_reboot_boot_session']==read(a/'diag/stage1_summary.json')['boot_session']!=boot,'boot')
 for when in ('before','after'):
  snaps.append(v[when+'_verify'])
  need(all(v['ioreg_v9bc_'+when].get(k)==n for k,n in wa.items()),'wa')
 need([i['name'] for i in ar['results']]==expected and sum(i['ok'] and i['rc']==0 for i in ar['results'])==ar['passed']==(19 if name=='latest' else 17),'A')
 fg=extra['p104_gen_workload_v3'];m=fg['metrics']
 need(fg['boot_session']==boot and ('boot='+boot) in fg['stdout'] and fg['rc']==0 and fg['ok'] and m['cb_checked']==m['cb_expected']==m['bg_draws']+m['fg_frames']>0 and m['bg_queues']==m['depth']==4 and all(m[k]==0 for k in ['reset_delta','rec801_delta','diag_delta','wake_to_delta','errors']),'p104')
 for item in extra.values():
  if isinstance(item,dict) and item['ok']:
   parsed={k:float(n) for k,n in re.findall(r'(\w+)=([\d.]+)(?:\s|$)',item['stdout'])}
   need(all(parsed.get(k)==val for k,val in item['metrics'].items()),'extra metrics')
 batch=[x for x in rows if x['group']==name];rr=v['part_b_native_cadence']['rounds']
 need(len(rr)==len(batch)==4,'rounds')
 for x,y in zip(batch,rr):
  need(x['tag']==y['tag'] and x['hits']==y['hit_2x'] and x['gt33']==y['gt33_count'] and y['expected_60hz']==1800 and y['non_pos_intervals']==0 and y['cb_errs']==0 and y['native_no_dyld'] and y['kernel_health_clean'],'round metrics')
  x['max_interval_ms']=y['dt_max_ms']
  if y['load']=='heavy':need(y['worker_full_coverage'] and y['worker_errors']==0 and x['ccs']>0,'worker')
  for k in (['csv','worker_csv'] if y['load']=='heavy' else ['csv']):
   h=sha(j/'cadence-csv'/y[k]);need(h==y[k+'_sha256'] and h not in seen,'duplicate or invalid csv');seen.add(h)
 amb=v['ambient_precheck']
 batches[name]=dict(source=str(p.relative_to(o.parent)),sha256=sha(p),verified_at=v['verified_at'],strict_pass=gate['replay'][name+'-B']['ok'],ambient={k:amb[k] for k in ['clean','ws_cpu_max','rcs_per_s','temps']},part_a=ar,extras=extra,rounds=batch,heavy_passed=sum(x['passed'] for x in batch[1:]),heavy_gt33=sum(x['gt33'] for x in batch[1:]))
for q in snaps:
 t=q['runtime_details']
 need(q['runtime_status']==q['install_status']=='PASS' and t['boot_session']==boot and t['loaded_uuid']==audit['module_uuid'] and t['build_tag']=='v9bc-vdboxwa-postcb-ambdiag' and len(t['zero_counters'])==10 and not any(t['zero_counters'].values()) and not t['reports']['dedup_current_boot'] and not t['reports']['unverified'] and len(q['install_details'])==6 and all(k['actual']==k['expected'] for k in q['install_details'].values()),'snapshots')
need(len(seen)==14 and len(wa)>=14,'evidence')
need((e/'targeted.log').read_text().strip().endswith('PASS'),'targeted')
report=dict(schema='K3502ZA-v9bc-review-1',as_of=final['read_at'],verdict='CONDITIONAL',automatic_latest='PASS',full_acceptance=False,manual={'short_sleep_wake':'PENDING','shutdown_cold_boot':'PENDING'},boot_session=boot,previous_boot=v['pre_reboot_boot_session'],kernel_uuid=rt['loaded_uuid'],build_tag=rt['build_tag'],snapshot_checks=len(snaps),counters=rt['zero_counters'],boot_wa=wa,wa_reasons={'9':'ReadbackMismatch','10':'AlreadySatisfied','11':'AlreadySatisfied','12':'ReadbackMismatch'},recovery_801='NOT_EXERCISED',efi=dict(status='PASS',unmounted=True,readonly=True,config_sha256=apply['after_config_sha256'],kernel_sha256=audit['sha256'],source='证据/efi_readonly.log'),libraries=final['install_details'],rollback_snapshot='v9ba',host_suites=14,deployment_cases=9,strict_cases_per_mode=12,batches=batches,distinct_verified_csv=len(seen),heavy_passed=sum(b['heavy_passed'] for b in batches.values()),heavy_total=6,independent_retest=dict(p202='PASS',guard49='PASS',p203_v3='PASS',av1_hw_hash_matched=[60,15],source='证据/targeted.log'),gate_test=gate,thermal_log='证据/thermal.log',limitations=['same boot','latest ambient precheck flagged','Part A archived summaries only','worker completion gaps','no steady idle power measurement','two manual tests pending'])
print(report['heavy_passed'],[(b['heavy_gt33'],b['heavy_passed']) for b in batches.values()])
(o/'post-reboot-verify.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
