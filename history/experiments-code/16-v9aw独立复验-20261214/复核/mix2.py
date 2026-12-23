"""180s stock v9aw native mixed validation, no configuration changes."""
from pathlib import Path
import time,datetime,subprocess as sp,sys,os,json,concurrent.futures
f=Path(__file__).resolve().parent;e=f.parent/'证据'
base=f.parents[1]/'07-增量诊断';u,=base.glob('20261213-v9au-*/tests')
samp=base/'20261201-AV1硬解适配/05-AV1显示隔离/samples'
lib=Path('/Library/GPUBundles/V9AV1')
env={k:v for k,v in os.environ.items() if not k.startswith(('V9','DYLD_','METAL_FIRST'))}
env['V9MTL_STATS_PATH']=str(lib/'libv9mtlinitfix.dylib')
keys=list(json.loads((e/'verify-start.json').read_text())['runtime_details']['zero_counters'])
def snap(index):
 d=json.loads(sp.check_output([sys.executable,'-B',f/'live.py']))
 print(index,d['time'],d['ws'],d['power'],flush=True)
 with (e/'mixed2-states.jsonl').open('a') as w:print(json.dumps(d),file=w)
 assert '10:37:51' in d['boot'] and not d['reports_since_boot'] and all(d['gpu'][k]==0 for k in keys)
 assert not any(d['trace'][k]['next'] for k in ('asus-gpu-reset-v1','asus-ui-timeout-v1'))
def job(args):
 opts={**env}
 if args[0]=='video':opts['METAL_FIRST']='1'
 start=time.time()
 a=sp.run([u/args[0],*args[1:]],env=opts,timeout=300,capture_output=True,text=True)
 return dict(name=args[0],start=start,end=time.time(),rc=a.returncode,output=a.stdout,err=a.stderr)
if sys.argv[1]=='wait':
 for i in range(170):
  if (e/'final-state.txt').exists() and 'epoch ' in (e/'final-state.txt').read_text():break
  time.sleep(7)
 else:raise RuntimeError('pair test incomplete')
start=time.monotonic();snap(0);n=0
with concurrent.futures.ThreadPoolExecutor(3) as pool:
 while time.monotonic()-start <180:
  n+=1
  pending=[pool.submit(job,args) for args in [['suite','--worker','4'],['video',samp/'av1-4k-10bit.mp4','hardware'],['vt_v2_v3_verify',lib/'libv9h264enc.dylib',lib/'libv9hevcenc.dylib']]]
  tail=[job([exe]) for exe in ('test_hdr10_xq_syphon_v46','test_xedrv_v23_plateau')]
  rows=[q.result() for q in pending]+tail
  with (e/'mixed2.jsonl').open('a') as w: print(json.dumps(dict(n=n,rows=rows)),file=w)
  snap(n)
  assert all(r['rc']==0 for r in rows),rows
print('DONE',n,round(time.monotonic()-start,2))
