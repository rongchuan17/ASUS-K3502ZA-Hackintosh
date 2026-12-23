from pathlib import Path
import sys,os,subprocess as sp,time,json,concurrent.futures as cf,re
from guard import main
def check(name):
 import contextlib
 with open(name+'.json','x') as f,contextlib.redirect_stdout(f):rc=main('bcs5')
 d=json.loads(Path(name+'.json').read_text())
 print(name,d['time'],d['issues'],{k:v for k,v in d['counters'].items() if k in ['bcs5-count','perf-rb-submits-ccs','wake-timeout-count']},flush=True)
 if rc or d['session']!='58355A89-F99D-4D11-8F8D-789A1085E8EA':raise RuntimeError('stop')
def test(name,mode,args):
 lib='/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib'
 exe=next(Path('..').glob('66-*/证据/dual' if mode=='dual' else '56-*/工具/detail'))
 env=dict(os.environ,V9MTL_INITFIX_LOG='1',V9MTL_INITFIX_DISABLE='1',V9MTL_V434_FORCE='1',DYLD_INSERT_LIBRARIES=lib,V9MTL_STATS_PATH=lib,OUTFILE=str(Path(name+'.bin').resolve()))
 assert not Path(name+'.bin').exists()
 r=sp.run([exe,*args],capture_output=True,env=env,timeout=42,text=True)
 Path(name+'.log').write_text(r.stdout+r.stderr)
 print(name,r.returncode,r.stdout.strip(),flush=True)
 return r.returncode==0 and len(re.findall('v9mtlinitfix v4[.]34:.*installed hooks',r.stderr))==1
name=sys.argv[1]
check(name+'-before')
try:
 if name.startswith('smoke'):ok=test(name,'dual',['2','12'])
 elif name.startswith('idle'):ok=test(name,'detail',['pace120','210'])
 elif name.startswith('load'):
  with cf.ThreadPoolExecutor(2) as pool:
   future=pool.submit(test,name+'-eight','dual',['8','1600'])
   time.sleep(.2)
   ok=test(name+'-frames','detail',['pace120','210']) and future.result()
 else:raise ValueError()
finally:check(name+'-after')
if not ok:sys.exit(11)
