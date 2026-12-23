import sys,copy,subprocess,json
from pathlib import Path
o=Path(__file__).resolve().parents[1];e=o/'证据';base=o.parent/'07-增量诊断'
a=next(base.glob('20261214-v9bd-WA*'));r=next(base.glob('20261214-v9bd-重启*'))
sys.path.insert(0,str(a/'deploy'))
import verify_v9bd_strict as g
result={}
for key,path in [('archive',r/'evidence'),('native',e/'native')]:
 p=path/'post_reboot_v9bd.json'
 v=json.loads(p.read_text())
 orig=json.loads((path/'v9bd_strict_verdict.json').read_text())
 orig.pop('evaluated_at',None)
 for flag in ['-B','-BO']:
  proc=subprocess.run([sys.executable,flag,g.__file__,str(p)],stdout=subprocess.PIPE,check=False)
  z=json.loads(proc.stdout);z.pop('evaluated_at')
  result[key+flag]=dict(rc=proc.returncode,same=orig==z,ok=z['overall_passed'],errors=z['failure_reasons'])
  assert orig==z and proc.returncode==int(not z['overall_passed'])
v=json.loads((r/'evidence'/'post_reboot_v9bd.json').read_text())
cases={}
for name in ['control','no_part_a_results','missing_csv_refs','reset_inconsistent','other_boot_p104','zero_cb_checked','copy_heavy','negative_lag','missing_runtime','no_telemetry','no_rounds','low_expected','p203_failed']:
 x=copy.deepcopy(v)
 b=x['part_b_native_cadence']['rounds'];p=x['part_a_extra_v9bd']['p104_gen_workload_v3']
 if name=='no_part_a_results':x['part_a_native_regression']['results']=[]
 if name=='missing_csv_refs':
  for m in b:
   for k in ('csv','csv_sha256','worker_csv','worker_csv_sha256'):m.pop(k,None)
 if name=='reset_inconsistent':b[1]['kernel_health_deltas']['xe-rec-resets']['after']=1
 if name=='other_boot_p104':p['boot_session']='other-boot'
 if name=='zero_cb_checked':p['metrics']['cb_checked']=0
 if name=='copy_heavy':b[2:]=[copy.deepcopy(b[1]),copy.deepcopy(b[1])]
 if name=='negative_lag':b[1]['host_lag_p99_ms']=-1
 if name=='missing_runtime':x['after_verify'].pop('runtime_details')
 if name=='no_telemetry':x.pop('ioreg_v9bd_after')
 if name=='no_rounds':b.clear()
 if name=='low_expected':b[1]['hit_expected_pct']=20
 if name=='p203_failed':x['part_a_extra_v9bd']['p203_sync_recovery']['ok']=False
 y=g.evaluate_receipt(x)
 cases[name]=dict(accepted=y['overall_passed'],errors=y['failure_reasons'])
print(result);print({k:t['accepted'] for k,t in cases.items()})
(e/'gates.json').write_text(json.dumps(dict(replay=result,synthetic_only=cases),ensure_ascii=False,indent=2)+'\n')
