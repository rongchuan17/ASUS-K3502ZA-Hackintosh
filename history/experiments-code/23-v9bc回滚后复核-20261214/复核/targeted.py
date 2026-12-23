from pathlib import Path
import re,json,sys,subprocess as sp,datetime,time,hashlib
o=Path(__file__).resolve().parents[1];e=o/'证据';base=o.parent/'07-增量诊断'
sys.path.insert(0,str(next(base.glob('20261214-v9bc-重启*'))))
import verify_v9bc_post_reboot as v
boot=json.loads((e/'start.json').read_text())['runtime_details']['boot_session']
def health():
 x=v.sample_ioreg_v9bc()
 if any(x.get(k)!=0 for k in v.d.CRITICAL_ZERO_KEYS) or x['xe-wa-boot-fw-ack-mask']!=15:raise RuntimeError('health')
if not (e/'native/post_reboot_v9bc.json').is_file():raise RuntimeError('batch still running')
out=e/'supplement'
out.mkdir()
if sp.check_output(['/usr/sbin/sysctl','-n','kern.bootsessionuuid'],text=True).strip()!=boot:raise RuntimeError('session')
for tag in ('quiet-1','quiet-2','heavy-1'):
 health()
 load=tag.split('-')[0]
 pre=v.dc.check_ambient_baseline(duration_s=3.0)
 pre['clean']=pre['ws_cpu_max']<=15 and pre['rcs_per_s']<=30
 (out/(tag+'-pre.json')).write_text(json.dumps(pre,indent=2))
 metrics,log=v.dc.run_cadence_round(out,tag,load,seconds=30,mode=12)
 (out/(tag+'.log')).write_text(log)
 (out/(tag+'.json')).write_text(json.dumps(v._enrich_cadence_metrics(metrics,log,30),indent=2))
 print(datetime.datetime.now().isoformat(),tag,pre['clean'],metrics['hit_expected_pct'],metrics['host_lag_p99_ms'],flush=True)
 health()
 time.sleep(2)
env=v.dc.clean_env({'V9MTL_STATS_PATH':'/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib'})
print('P104',hashlib.sha256(v.GEN4Q_BIN.read_bytes()).hexdigest())
for i in range(3):
 health()
 q=sp.run([str(v.GEN4Q_BIN)],env=env,text=True,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=90)
 print(datetime.datetime.now().isoformat(),q.returncode,q.stdout.strip(),flush=True)
 m=v._parse_kv_metrics(next(l for l in q.stdout.splitlines() if l.startswith('P104_GEN_V3')))
 if q.returncode or 'boot='+boot not in q.stdout or not (m['cb_checked']==m['cb_expected']==2880+m['fg_frames']>2880 and m['boot_matched']==m['counters_valid']==m['cb_exact']==m['kernel_clean']==1 and m['errors']==0):raise RuntimeError('P104')
 health()
 if i!=2:time.sleep(3)
print('PASS')
import finalcheck
