from pathlib import Path
import json,csv,hashlib
o=Path(__file__).resolve().parents[1]; e=o/'证据'
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
start=read(e/'start.json');final=read(e/'final.json')
assert final['runtime_details']['boot_session']==start['runtime_details']['boot_session']
assert final['install_status']==final['runtime_status']=='PASS'
orig=final['install_details']['libv9mtlinitfix.dylib']['actual']
assert orig==start['install_details']['libv9mtlinitfix.dylib']['actual']==sha(Path('/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib'))
test=read(e/'v418-regression/v418_regression.json')
extras=read(e/'compare/extra.json')
desk=read(sorted(e.glob('desktop-*/summary.json'))[-1])
cfg=desk['after']
assert cfg['fan']['CurrentMode']==0 and not cfg['fan']['LeaseActive'] and not cfg['fan']['RecoveryRequired']
assert '120.00Hz' in cfg['power']
assert [cfg['config'][k] for k in ['epp','high_pri_credits','fw_grace_ms']]==[48,16,15]
records=[]
for tag in ['1A','2B','3B','4A']:
 q=read(e/'compare'/(tag+'.json'))
 version='v4.17' if tag.endswith('A') else 'v4.18'
 assert sorted(q['versions'])==sorted([[version,p] for p in ['cadence_probe_v7','bg_load_worker_v2']])
 assert q['worker_full_coverage'] and not q['worker_errors'] and q['kernel_health_clean'] and not q['cb_errs']
 assert q['worker_csv_sha256']==sha(e/'compare'/q['worker_csv'])
 ok=min(q['hit_valid_pct'],q['hit_expected_pct'])>=95 and q['host_lag_p50_ms']<=32 and q['host_lag_p99_ms']<=45
 rec={k:q[k] for k in ['tag','hit_valid_pct','hit_expected_pct','host_lag_p50_ms','host_lag_p99_ms','pregpu_p99_ms','gpu_p99_ms','worker_batches','loaded_power','tcxc_during_min_max','ws_cpu_during_median']}
 rec.update(library=version,rcs=q['engine_deltas']['xe-perf-rb-submits-rcs'],threshold_pass=ok)
 records.append(rec)
z=dict(time=final['read_at'],boot=final['runtime_details']['boot_session'],installed='v9bc + v4.17',installed_sha256=orig,system_install=final['install_status'],runtime=final['runtime_status'],baseline_control=cfg,staged='v4.18',staged_sha256=sha(o/'候选/libv9mtlinitfix.dylib'),installed_candidate=False,regression_passed=test['passed'],extra_pass=extras['all_passed'],cadence=records,desktop=desk['samples'],manual_shutdown_and_sleep='unverified_after_rollback',status='unresolved')
(o/'verification.json').write_text(json.dumps(z,indent=2,ensure_ascii=False)+'\n')
print(z['runtime'],z['regression_passed'],sum(r['threshold_pass'] for r in records))
