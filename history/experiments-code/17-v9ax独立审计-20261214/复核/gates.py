from offline import *
import run_v9ax_post_reboot_native as n
from unittest.mock import patch
from types import SimpleNamespace
from contextlib import redirect_stdout
import io,re
native=c/'evidence/post-reboot-native'
raw=(native/'03-p105-native.log').read_text().split('=== rate1080_v3')[0]
for label in ['original','flat_dynamic_4Mbps','lost_one_case','bad_return','missing_encoder_frames','no_rt_done','rt_0_for_one_sec']:
 text=raw
 if label=='flat_dynamic_4Mbps':
  text=re.sub(r'(?m)^SEG dyn_switch_1080p_hevc (\d+) kbps=\S+',r'SEG dyn_switch_1080p_hevc \1 kbps=4000.00',text)
  text=re.sub(r'(?m)^(CASE name=dyn_switch[^\n]+?)actual_kbps=\S+ steady_kbps=\S+',r'\1actual_kbps=4000 steady_kbps=4000',text)
 elif label=='lost_one_case':text='\n'.join(l for l in raw.splitlines() if 'dyn_switch' not in l)
 elif label=='missing_encoder_frames':text=text.replace('enc=1800 dec=1800','enc=1799 dec=1799')
 elif label=='no_rt_done':text='\n'.join(l for l in raw.splitlines() if not l.startswith('SEG rt_uniq'))
 elif label=='rt_0_for_one_sec':text=re.sub(r'(?m)^(SEG rt_uniq_scroll_1080p_2500_hevc 0 .*?)rt_done=30',r'\1rt_done=0',raw)
 assert text!=raw or label in ('bad_return','original')
 with tempfile.TemporaryDirectory() as tmp:
  n.EV_NATIVE=Path(tmp)
  with patch.object(n,'sample_desktop',return_value={}),patch.object(n.sp,'run',return_value=SimpleNamespace(returncode=int(label=='bad_return'),stdout=text)),patch.object(n,'run_step',return_value=dict(rc=0,elapsed_s=1,output='')),redirect_stdout(io.StringIO()):
   n.stage_p105()
  s=json.loads((Path(tmp)/'03-p105-native.json').read_text())['p105_suite_v2']
  print(label,s['rc'],s['passed_cases'],s['total_cases'],s['failures'])
