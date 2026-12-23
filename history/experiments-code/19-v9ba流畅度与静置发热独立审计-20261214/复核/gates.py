from pathlib import Path
import sys,copy,json
o=Path(__file__).resolve().parents[1];base=o.parent/'07-增量诊断'
a=next(base.glob('20261214-v9ba-审计*'));r=next(base.glob('20261214-v9ba-重启*'))/'evidence'
sys.path.insert(0,str(a/'deploy'))
from verify_v9ba_strict import evaluate_receipt
source=json.loads((r/'post_reboot_v9ba.json').read_text())
for case in ['actual','low_hit','no_rounds','missing_counter','inconsistent_reset','no_csv','worker_missing','extra_failed','no_extra','latency_negative','sleep_failed','efi_failed','missing_log']:
 d=copy.deepcopy(source)
 rounds=d['part_b_native_cadence']['rounds'];h=rounds[1]
 if case=='low_hit':h['hit_expected_pct']=20
 if case=='no_rounds':rounds.clear()
 if case=='missing_counter':del h['kernel_health_deltas']['xe-rec-resets']
 if case=='inconsistent_reset':h['kernel_health_deltas']['xe-rec-resets']['after']=1
 if case=='no_csv':
  for x in rounds:x.pop('csv');x.pop('csv_sha256')
 if case=='worker_missing':h['worker_csv']='absent.worker.csv'
 if case=='extra_failed':
  d['part_a_extra_v9ba']['all_passed']=False
  d['part_a_extra_v9ba']['p104_gen_workload_v3'].update(rc=2,ok=False)
 if case=='no_extra':del d['part_a_extra_v9ba']
 if case=='latency_negative':h['host_lag_p99_ms']=-1
 if case=='sleep_failed':d['after_verify']['sleep_status']='FAIL'
 if case=='efi_failed':d['after_verify']['efi_status']['status']='FAIL'
 v=evaluate_receipt(d,evidence_dir=r,log_path=r/('absent.log' if case=='missing_log' else 'post_reboot_v9ba.log'))
 print(case,v['overall_passed'],v['runtime_health_verdict'],v['power_sleep_shutdown_verdict'],v['efi_verdict'])
