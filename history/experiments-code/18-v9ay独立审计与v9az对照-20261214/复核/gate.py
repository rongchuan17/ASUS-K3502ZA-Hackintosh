# Offline only: load the original main function, mock every hardware or workload call.
import ast,sys,json,datetime,copy,tempfile,contextlib,io,argparse
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
o=Path(__file__).resolve().parents[1]
z=next((o.parent/'07-增量诊断').glob('*v9az*重载*'))
p=z/'deploy/verify_v9az_post_reboot.py'
tree=ast.parse(p.read_text())
tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main']
doc=json.loads((z/'evidence/post-reboot-v9az/post_reboot_v9az.json').read_text())
PRE_REBOOT_UUID=doc['pre_reboot_boot_session']
WORK=z
d=SimpleNamespace(EXPECTED_MODULE_UUID=None,cmd_verify_post_reboot=Mock(return_value=doc['after_verify']))
run_part_a_native_regression=Mock(return_value=(doc['part_a_native_regression'],[]))
exec(compile(tree,str(p),'exec'))
for case in ['original','fresh_low_hits','reuse_no_rounds','reuse_bad_worker','reuse_missing_counter','reuse_zero_rcs','reuse_one_health_failure']:
 rows=copy.deepcopy(doc['part_b_native_cadence']['rounds'])
 sys.argv=[p.name]
 with tempfile.TemporaryDirectory() as t:
  EV=Path(t); file=EV/'post_reboot_v9az.json'
  if case=='fresh_low_hits':
   for r in rows:r.update(hit_valid_pct=20,hit_expected_pct=19)
  if case.startswith('reuse'):
   sys.argv.append('--reuse-cadence')
   if case=='reuse_no_rounds':rows=[]
   if case=='reuse_bad_worker':rows[1].update(worker_full_coverage=False,worker_errors=3)
   if case=='reuse_missing_counter':rows[1]['kernel_health_deltas']['xe-rec-resets']=dict(before=None,after=None,delta=None)
   if case=='reuse_zero_rcs':rows[1]['engine_deltas']['xe-perf-rb-submits-rcs']=0
   if case=='reuse_one_health_failure':rows[1]['kernel_health_clean']=False
   file.write_text(json.dumps(dict(boot_session=doc['boot_session'],part_b_native_cadence=dict(rounds=rows))))
   (EV/'post_reboot_v9az.log').write_text('=== native-quiet-r1 ===')
  run_cadence_round=Mock(side_effect=[(r,'') for r in rows])
  try:
   with contextlib.redirect_stdout(io.StringIO()):main()
  except AssertionError:pass
  print(case,'all_passed=',json.loads(file.read_text())['all_passed'])
