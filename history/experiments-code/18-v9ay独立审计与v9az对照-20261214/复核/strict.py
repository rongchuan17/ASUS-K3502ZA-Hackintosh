"""Offline second opinion on the archived v9az receipt. No system or driver calls."""
from pathlib import Path
import csv,re,json,hashlib
o=Path(__file__).resolve().parents[1]
z=next((o.parent/'07-增量诊断').glob('20261214-v9az-*重载*'))
p=z/'evidence/post-reboot-v9az'
doc=json.loads((p/'post_reboot_v9az.json').read_text())
raw=(p/'post_reboot_v9az.log').read_text()
data={r['tag']:r for r in csv.DictReader((o/'证据/cadence.csv').open()) if r['group']=='AZ'}
tests=doc['part_a_native_regression']['results']
rows=doc['part_b_native_cadence']['rounds']
want=['native-quiet-r1']+['native-heavy-r'+str(i) for i in (1,2,3)]
boot=doc['boot_session']
print('regression',len(tests)==len(set(r['name'] for r in tests))==19 and all(r['ok'] and r['rc']==0 for r in tests))
print('native_install_and_runtime',boot!=doc['pre_reboot_boot_session'] and all(d['install_status']==d['runtime_status']=='PASS' and d['runtime_details']['boot_session']==boot and not d['runtime_details']['reports']['dedup_current_boot'] for d in (doc['before_verify'],doc['after_verify'])))
keys={'xe-'+k for k in ['rec-resets','rec-801-seen','wake-timeout-count','gpu-reset-diag-count','wake-nonbcs-timeout-count','wake-bcs-timeout-count']}
full=[r['tag'] for r in rows]==want and len(data)==4
passes=[]
for r in rows:
 tag=r['tag'];record=data[tag];heavy=tag.startswith('native-heavy')
 ok=(record['boot']==boot and r['load']==('heavy' if heavy else 'quiet') and record['diff']=='{}' and r['native_no_dyld'] and r['cb_errs']==0 and r['kernel_health_clean'] and r['sec']==30 and r['max_fps']==120 and (r['mode'],r['buffers'],r['max_inflight'],r['slack_periods'])==(12,3,1,2) and record['sha256']==hashlib.sha256((p/r['csv']).read_bytes()).hexdigest())
 counters=r['kernel_health_deltas']
 ok=ok and all(k in counters and counters[k]['before']==counters[k]['after']==counters[k]['delta']==0 for k in keys)
 if heavy:
  segment=raw.split('=== '+tag+' ===')[1].split('\n=== ')[0]
  t0=re.search(r'WORKER_START .*?iters=2200 threads=65536 wall=([0-9.]+)',segment)
  t1=re.search(r'WORKER_END .*?batches=([0-9]+) errors=0 wall=([0-9.]+)',segment)
  ok=bool(ok and t0 and t1 and r['worker_errors']==0 and r['worker_full_coverage'] and int(t1[1])==r['worker_batches']>0 and float(t0[1])<=r['probe_wall_start']+.05 and float(t1[2])>=r['probe_wall_end']-.15)
  passes.append(ok and int(record['hit_2x'])>=.95*max(int(record['valid_intervals']),1799))
 full=full and ok
 print(tag,'inputs_valid',ok,'valid%',record['hit_valid_pct'],'expected%',record['hit_expected_pct'],'rcs',record['rcs'])
print('heavy_double_95',passes, 'all_3_pass',full and len(passes)==3 and all(passes))
