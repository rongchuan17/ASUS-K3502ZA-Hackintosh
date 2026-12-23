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
import subprocess,sys
verdict=read(e/'native/v9bc_strict_verdict.json');verdict.pop('evaluated_at',None)
for mode in ['-B','-BO']:
 proc=subprocess.run([sys.executable,mode,str(a/'deploy/verify_v9bc_strict.py'),str(e/'native/post_reboot_v9bc.json')],stdout=subprocess.PIPE)
 g=json.loads(proc.stdout);g.pop('evaluated_at',None)
 need(g==verdict and proc.returncode==int(not g['overall_passed']),'gate replay')
need((e/'history.log').read_bytes()==(e/'history-after.log').read_bytes(),'history')
snaps=[read(e/(k+'.json')) for k in ('start','end','final')]
batches={};seen=set()
expected='res_r15_5rounds_105w test_p202_resource_sync test_v410_sync_edges test_v411_resources_extended test_v411_clear_extended test_v24_mipmap_full guard49 edges managed test_hdr10_xq_syphon_v46 depth:D32-65 depth:D32S8-65 depth:D32-load depth:D32S8-split stencil:d32s8 stencil:split stencil:post video:av1-1080p-8bit video:av1-4k-10bit'.split()
for name,j in [('native',e/'native')]:
 p=j/'post_reboot_v9bc.json';v=read(p);ar=v['part_a_native_regression'];extra=v['part_a_extra_v9bc']
 need(v['boot_session']==boot and v['pre_reboot_boot_session']==read(next(o.parent.glob('22-v9bd*'))/'post-reboot-verify.json')['boot_session']!=boot,'boot')
 for when in ('before','after'):
  snaps.append(v[when+'_verify'])
  need(all(v['ioreg_v9bc_'+when].get(k)==n for k,n in wa.items()),'wa')
 need([i['name'] for i in ar['results']]==expected and sum(i['ok'] and i['rc']==0 for i in ar['results'])==ar['passed']==19,'A')
 fg=extra['p104_gen_workload_v3'];m=fg['metrics']
 need(fg['boot_session']==boot and ('boot='+boot) in fg['stdout'] and fg['rc']==0 and fg['ok'] and m['cb_checked']==m['cb_expected']==m['bg_draws']+m['fg_frames']>0 and m['bg_queues']==m['depth']==4 and all(m[k]==0 for k in ['reset_delta','rec801_delta','diag_delta','wake_to_delta','errors']),'p104')
 for item in extra.values():
  if isinstance(item,dict) and item['ok']:
   parsed={k:float(n) for k,n in re.findall(r'(\w+)=([\d.]+)(?:\s|$)',item['stdout'])}
   if 'boot' in item['metrics']:
    need(item is fg and ('boot='+boot) in item['stdout'].split() and item['metrics']['boot']==float(re.match(r'\d+',boot)[0]),'UUID parsing anomaly')
   need({k:val for k,val in item['metrics'].items() if k!='boot'}==parsed,'extra metrics')
 batch=[x for x in rows if x['group']==name];rr=v['part_b_native_cadence']['rounds']
 need(len(rr)==len(batch)==4,'rounds')
 for x,y in zip(batch,rr):
  need(x['tag']==y['tag'] and x['hits']==y['hit_2x'] and x['gt33']==y['gt33_count'] and y['expected_60hz']==1800 and y['non_pos_intervals']==0 and y['cb_errs']==0 and y['native_no_dyld'] and y['kernel_health_clean'],'round metrics')
  x['max_interval_ms']=y['dt_max_ms']
  if y['load']=='heavy':need(y['worker_full_coverage'] and y['worker_errors']==0 and x['ccs']>0,'worker')
  for k in (['csv','worker_csv'] if y['load']=='heavy' else ['csv']):
   h=sha(j/'cadence-csv'/y[k]);need(h==y[k+'_sha256'] and h not in seen,'duplicate or invalid csv');seen.add(h)
 amb=v['ambient_precheck']
 batches[name]=dict(source=str(p.relative_to(o.parent)),sha256=sha(p),verified_at=v['verified_at'],strict_pass=verdict['overall_passed'],ambient={k:amb[k] for k in ['clean','ws_cpu_max','rcs_per_s','temps']},part_a=ar,extras=extra,rounds=batch,heavy_passed=sum(x['passed'] for x in batch[1:]),heavy_gt33=sum(x['gt33'] for x in batch[1:]))
for q in snaps:
 t=q['runtime_details']
 need(q['runtime_status']==q['install_status']=='PASS' and t['boot_session']==boot and t['loaded_uuid']=='BE82D66A-1FD6-3D10-8731-E5B1FBA61479' and t['build_tag']=='v9bc-vdboxwa-postcb-ambdiag' and len(t['zero_counters'])==10 and not any(t['zero_counters'].values()) and not t['reports']['dedup_current_boot'] and not t['reports']['unverified'] and len(q['install_details'])==6 and all(k['actual']==k['expected'] for k in q['install_details'].values()),'snapshots')
need(len(seen)==7 and len(wa)>=14,'evidence')
from fractions import Fraction
native=e/'native'
checks=[json.loads(l) for l in (native/'checks.jsonl').read_text().splitlines()]
need(len(checks)==49 and all(len(x['health'])==10 and all(y==0 for y in x['health'].values()) for x in checks),'between-step health')
for name in expected:
 log=native/(name.replace(':','-')+'.log')
 need(log.is_file(),name)
s=(native/'res_r15_5rounds_105w.log').read_text()
windows=[dict(re.findall(r'(\w+)=(\d+)',l)) for l in s.splitlines() if l.startswith('window ')]
need(len(windows)==105 and all(w['failed']==w['px']=='0' and int(w['drains'])>=16 for w in windows),'resources')
samples=next(base.glob('20261201-AV1*/05-AV1显示隔离/samples'))
video={}
for clip,n in [('av1-1080p-8bit',60),('av1-4k-10bit',15)]:
 s=(native/('video-'+clip+'.log')).read_text()
 actual=[(Fraction(t),h) for t,h in re.findall(r'frame_sha256 pts=(-?\d+/\d+) ([a-f0-9]{64})',s)]
 ref=[l.split()[-1] for l in (samples/(clip+'.software.framehash')).read_text().splitlines() if l.startswith('0,')]
 need('using_hw=yes' in s and all(re.search(r'\b'+k+r'=0\b',s) for k in ['callback_errors','hash_errors','submission_errors','finish','wait']),'hw')
 need(len(set(t for t,h in actual))==len(ref)==n and [h for t,h in sorted(actual)]==ref,'frame hashes')
 video[clip]=n
for b in batches.values():
 m=b['extras']['p203_sync_recovery']['metrics']
 need(m['cooldown_noncrit_throt']>0 and m['cooldown_crit_bypass']>0 and m['recovery_normal_ok']>0 and all(m[k]==0 for k in ('recovery_noncrit_throt','sync_failed','px_err','cb_err')),'P203')
 need(b['strict_pass']==all(x['passed'] for x in b['rounds']),'replay vs traces')
bc=read(next(o.parent.glob('21-v9bc*'))/'post-reboot-verify.json')
bd=read(next(o.parent.glob('22-v9bd*'))/'post-reboot-verify.json')
rollback=read(e/'rollback.json')
need(rollback['kernel_sha256']==bc['efi']['kernel_sha256'] and rollback['config_sha256']==bc['efi']['config_sha256'] and rt['loaded_uuid']==bc['kernel_uuid'],'bc restored')
need(wa==bc['boot_wa'],'boot WA')
for q in snaps:
 need(q['runtime_details']['console_output_black']=='armed-v2-csc-hold' and all(q['install_details'][k]['actual']==n for k,n in rollback['userland'].items()),'console & userland')
print('boot',boot,'health checks',len(checks),'AV1',video)
print('ambient',b['ambient'],'heavy',b['heavy_passed'],'>33ms',b['heavy_gt33'])
report=dict(schema='v9bc-rollback-review-1',as_of=final['read_at'],restoration='PASS',automatic='PASS' if b['strict_pass'] else 'FAIL',full_acceptance=False,manual=dict(short_sleep_wake='PENDING',shutdown_cold_boot='PENDING'),boot_session=boot,previous_boot_session=v['pre_reboot_boot_session'],kernel_uuid=rt['loaded_uuid'],build_tag=rt['build_tag'],snapshot_count=len(snaps),health_checks=len(checks),counters=rt['zero_counters'],boot_wa=wa,recovery_801='NOT_EXERCISED',rollback=rollback,batch=b,verified_csv=len(seen),av1_hw_hashes_verified=video,step_details=read(e/'details.json'),gate_both_modes_verified=True,strict_failure_reasons=verdict['failure_reasons'],prior_heavy_gt33=dict(bc_latest=bc['batches']['latest']['heavy_gt33'],bd_archive=bd['batches']['archive']['heavy_gt33'],bd_native=bd['batches']['native']['heavy_gt33']),limitations=['one boot','power checks pending','background differs between runs','full boot id checked from P104 stdout'])
def hashes(d):
 return re.findall(r'\b[a-f0-9]{64}\b',(d/'native.log').read_text())
need(len(hashes(e))==23 and hashes(e)==hashes(next(o.parent.glob('22-v9bd*'))/'证据'),'same benchmarks')
supp=read(e/'supplement.json')
report.update(supplement=supp,matched_benchmark_digest_entries=23,all_rounds_passed_count=sum(x['passed'] for x in rows+supp['rounds']),all_rounds_count=len(rows)+len(supp['rounds']),thermal_log='证据/thermal.log',frame_distribution='证据/distribution.csv',P104_boot_id_source='full UUID in stdout, ignored truncated numeric prefix',prior_session_source='v9bd runtime receipt replaces hardcoded historical v9ba session for current run')
(o/'post-reboot-verify.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
