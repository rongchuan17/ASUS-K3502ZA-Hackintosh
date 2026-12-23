"""Exercise reporting criteria with synthetic missing fields. Never changes live data."""
from pathlib import Path
import plistlib,sys
from unittest.mock import patch
root=Path(__file__).resolve().parents[2]; c,=(root/'07-增量诊断').glob('20261213-v9av-*')
sys.path.insert(0,str(c/'deploy'))
import deploy_v9av as dv
u='B6C9A0DC-D692-3866-B1E7-53C41A937CF7'
for case in ['healthy','missing_nonbcs','missing_fw','unreadable_log','black_zero','rec_reset','diag_reset','wake_timeout','fw_request_timeout','guard']:
 def fake(args,**kw):
  if 'kmutil' in args[0]:return 'com.StezzaPilot.NootedGreen '+u
  if 'sysctl' in args[0]:
   if case=='unreadable_log':raise RuntimeError('simulated missing boot time')
   return 'sec = 1'
  if '-k' in args:
   return plistlib.dumps({'asus-bcs-wake-source-build':dv.EXPECTED_BUILD_TAG,'asus-console-output-black':0 if case=='black_zero' else 'armed-v2-csc-hold'})
  obj={'xe-rec-resets':int(case=='rec_reset'),'xe-gpu-reset-diag-count':int(case=='diag_reset'),'xe-wake-timeout-count':int(case=='wake_timeout'),'xe-fwack-timeouts':0,'xe-wake-nonbcs-timeout-count':0,'xe-fwack-req-timeouts':int(case=='fw_request_timeout'),'xe-csb-invalid-bank-guards':int(case=='guard')}
  if case=='missing_nonbcs':del obj['xe-wake-nonbcs-timeout-count']
  if case=='missing_fw':del obj['xe-fwack-timeouts']
  return plistlib.dumps(obj)
 with patch.object(dv.subprocess,'check_output',side_effect=fake),patch.object(Path,'glob',return_value=[]):
  h=dv.collect_runtime_health(u)
 print(case,'runtime_ok',h['runtime_ok'],h.get('reports_error',''))
