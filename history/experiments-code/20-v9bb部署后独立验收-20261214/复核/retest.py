"""Same boot, stage B only. Preserve old stage A and identify its source explicitly."""
from pathlib import Path
import sys,subprocess as sp,json,time,datetime,hashlib,os,re,threading
o=Path(__file__).resolve().parents[1];base=o.parent/'07-增量诊断';e=o/'证据';p=e/'复测'
p.mkdir(exist_ok=False)
a=next(base.glob('20261214-v9bb-审计*'));r=next(base.glob('20261214-v9bb-重启*'))/'evidence'
src=r.parent/'verify_v9bb_post_reboot.py'
code=src.read_text().replace('EV = ACCEPT_DIR / "evidence"','EV = p')
g=dict(__file__=str(src),__name__='cadence_only',p=p)
exec(compile(code,str(src),'exec'),g)
d=g['d'];old=r/'post_reboot_v9bb.json';v=json.loads(old.read_text())
log=(r/'post_reboot_v9bb.log').read_text().split('=== native-quiet-r1 ===')[0]
def stamp():return datetime.datetime.now().isoformat()
def check():
 b=d.cmd_verify_post_reboot(Path('/'),check_runtime=True,expected_uuid=d.EXPECTED_MODULE_UUID,candidate_root=a)
 if b['runtime_details']['boot_session']!=v['boot_session'] or b['runtime_status']!='PASS' or b['install_status']!='PASS':raise RuntimeError('boot or health changed')
 return b
def sample():
 while not stop.is_set():
  try:
   s=sp.check_output([str(o/'复核/sensors')],text=True).splitlines()
   idle=min(map(int,re.findall(r'"HIDIdleTime" = (\d+)',sp.check_output(['ioreg','-r','-c','IOHIDSystem','-d1'],text=True))))/1e9
   ps=sp.check_output(['/bin/ps','-axo','pcpu,comm'],text=True)
   dct={}
   for ln in ps.splitlines()[1:]:
    c,exe=ln.strip().split(None,1);name=exe.split('/')[-1]
    if name.startswith(('WindowServer','Codex','cadence_probe','bg_load_worker','SCIM_Extension','ChatGPT','ControlCenter','WindowManager')):dct[name]=round(dct.get(name,0)+float(c),2)
   with (p/'ambient.jsonl').open('a') as fp: print(json.dumps(dict(wall=time.time(),cpu=s[0],idle=idle,temps={l[:4]:int(l.split('=')[-1],16)/256 for l in s if 'sp78' in l},process=dct)),file=fp)
  except Exception as ex:print(str(ex)[:110])
  stop.wait(5)
oldVerdict=g['evaluate_receipt'](v,evidence_dir=r,log_path=old.with_suffix('.log'))
if not all(oldVerdict[k]=='PASS' for k in ['native_functional_verdict','extra_functional_verdict','install_verdict','runtime_health_verdict']):raise RuntimeError('old receipt incomplete')
v['provenance']=dict(stage_A_source=str(old.relative_to(o.parent)),stage_A_sha256=hashlib.sha256(old.read_bytes()).hexdigest(),stage_A_time=v['verified_at'],stage_B_start=stamp(),stage_B_only=True)
v['before_verify']=check();v['ioreg_v9bb_before']=g['sample_ioreg']()
stop=threading.Event();threading.Thread(target=sample,daemon=True).start()
print('ready',stamp(),flush=True)
runs=[];time.sleep(8)
for tag,load in [('native-quiet-r1','quiet')]+[('native-heavy-r'+str(i),'heavy') for i in [1,2,3]]:
 if any(g['sample_ioreg']().get(k)!=0 for k in g['HEALTH_KEYS']):raise RuntimeError('counter issue')
 if 'CPU_Speed_Limit' in (therm:=sp.check_output(['pmset','-g','therm'],text=True)) and re.search(r'CPU_Speed_Limit\s*=\s*(?!100\b)\d+',therm):raise RuntimeError('CPU limited')
 print('starting',tag,stamp(),flush=True)
 m,txt=g['run_cadence_round'](tag,load,seconds=30.0)
 print(tag,m['shown'],m['hit_valid_pct'],m['hit_expected_pct'],m['host_lag_p99_ms'],flush=True)
 runs.append(m);log+='\n'+txt
 (p/'progress.json').write_text(json.dumps(runs,indent=2))
 if not m['kernel_health_clean'] or m['cb_errs'] or any(x['delta']!=0 for x in m['kernel_health_deltas'].values()):raise RuntimeError('health drift')
stop.set()
v['part_b_native_cadence']=dict(rounds=runs,heavy_rcs_submits=[m['engine_deltas']['xe-perf-rb-submits-rcs'] for m in runs[1:]],heavy_hit_valid_pcts=[m['hit_valid_pct'] for m in runs[1:]])
v['after_verify']=check();v['ioreg_v9bb_after']=g['sample_ioreg']();v['verified_at']=stamp()
(p/'combined.json').write_text(json.dumps(v,indent=2))
(p/'combined.log').write_text(log)
ver=g['evaluate_receipt'](v,evidence_dir=p,log_path=p/'combined.log')
(p/'verdict.json').write_text(json.dumps(ver,indent=2))
print('finished',stamp(),ver['overall_passed'],ver['failure_reasons'])
