from pathlib import Path
import re,json,sys,subprocess as sp,datetime,time,hashlib
from fractions import Fraction
o=Path(__file__).resolve().parents[1];e=o/'证据';base=o.parent/'07-增量诊断'
r=next(base.glob('20261214-v9bc-重启*'))
sys.path.insert(0,str(r))
import verify_v9bc_post_reboot as v
doc=json.loads((r/'evidence/post_reboot_v9bc.json').read_text())
def must(c):
 if not c:raise ValueError('stopped after failed check')
def verify(tag):
 q=v.d.cmd_verify_post_reboot(Path('/'),check_runtime=True,expected_uuid=v.d.EXPECTED_MODULE_UUID,candidate_root=v.V9BC_WORK)
 (e/(tag+'.json')).write_text(json.dumps(q,indent=2))
 must(q['install_status']==q['runtime_status']=='PASS' and q['runtime_details']['boot_session']==doc['boot_session'])
def health():
 x=v.sample_ioreg_v9bc()
 must(all(x.get(k)==0 for k in v.d.CRITICAL_ZERO_KEYS))
def run(name,binary,args=[],env=None):
 health();env=env or v.dc.clean_env({'V9MTL_STATS_PATH':'/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib'})
 q=v._run_step(name,[str(binary),*args],env,timeout=90)
 (e/(name+'.log')).write_text(q['output'])
 print(datetime.datetime.now().isoformat(),name,'rc',q['rc'],'binary',hashlib.sha256(Path(binary).read_bytes()).hexdigest(),flush=True)
 must(q['rc']==0);health()
 return q['output']
verify('before-extra')
for name in ['test_p202_resource_sync','guard49']:run(name,v._resolve_bin(name))
s=run('sync-v3',v.P203_BIN)
m={k:int(x) for k,x in re.findall(r'(\w+)=(\d+)',s)}
must(m['cooldown_noncrit_throt']>0 and m['cooldown_crit_bypass']>0 and m['recovery_normal_ok']>0 and all(m[k]==0 for k in ['sync_failed','cb_err','px_err','recovery_noncrit_throt']))
for name in ['av1-1080p-8bit','av1-4k-10bit']:
 s=run(name,v._resolve_bin('video'),[str(v.SAMPLES/(name+'.mp4')),'hardware'],v.dc.clean_env({'METAL_FIRST':'1','K3502ZA_VT_FRAME_SHA256':'1'}))
 actual=[(Fraction(t),h) for t,h in re.findall(r'frame_sha256 pts=(-?\d+/\d+) ([a-f0-9]{64})',s)]
 ref=[l.split()[-1] for l in (v.SAMPLES/(name+'.software.framehash')).read_text().splitlines() if l.startswith('0,')]
 must('using_hw=yes' in s and all(k+'=0' in s for k in ['callback_errors','hash_errors','submission_errors','finish','wait']))
 must(len(set(t for t,h in actual))==len(ref)>0 and [h for t,h in sorted(actual)]==ref)
 print(name,'hardware, unique timestamps, reference hashes matched:',len(ref))
verify('after-extra')
print('PASS')
