from pathlib import Path
import contextlib,sys,json,copy,io,tempfile
from unittest.mock import patch
f=Path(__file__).resolve().parent;e=f.parent/'证据'
c,=(f.parents[1]/'07-增量诊断').glob('20261213-v9aw-*')
sys.path.insert(0,str(c/'tests'));import verify_v9aw_post_reboot as v
d=v.d
data=json.loads((e/'verify-start.json').read_text())
a=data['runtime_details'];b=a['boot_session']
def exercise(kind):
 before,after=copy.deepcopy(a),copy.deepcopy(a)
 if kind=='cross':after['boot_session']='AAAA1111-1111-2222-3333-444444444444'
 if kind=='delta':
  before['zero_counters']['xe-rec-resets']=1
  before['runtime_status']='FAIL'
 if kind=='missing':
  before['zero_counters']['xe-fwack-timeouts']=None
  before['runtime_status']='UNVERIFIED'
 temp=Path(tmp);out=temp/'result.json'
 with patch.object(v,'EVIDENCE_DIR',temp),patch.object(v,'capture_live_snapshot',side_effect=[before,after]),patch.object(d,'cmd_verify_post_reboot',return_value=data),patch.object(v.time,'sleep'),patch.object(sys,'argv',['verify','--out',str(out)]),contextlib.redirect_stdout(io.StringIO()):
  v.main()
 r=json.loads(out.read_text())
 print(kind,'same boot',before['boot_session']==after['boot_session'],'graphics',r['graphics_status'],'delta_clean',r['delta_clean'],'before',Path(r['before_snapshot']).name)
with tempfile.TemporaryDirectory() as tmp:
 for k in ('normal','cross','delta','missing'):exercise(k)
 with tempfile.TemporaryDirectory() as rd:
  def rep(i,sec):
   (Path(rd)/f'Kernel_{i}.gpuRestart').write_text(f'Date/Time:           Mon Dec 14 10:38:{sec:02d} 2026\nSignature:           801\n')
  rep(1,10);rep(2,11)
  r=d.classify_diagnostic_reports([Path(rd)],a['boot_sec'],b)
  print('distinct time same signature',len(r['current_boot']),len(r['dedup_current_boot']),len(r['unverified']))
