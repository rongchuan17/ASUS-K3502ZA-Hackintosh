import sys,os,json,subprocess as sp,datetime,time,concurrent.futures as cf,hashlib
from pathlib import Path
f=Path(__file__).resolve().parent;e=f.parent/'证据';base=f.parents[1]
c,=(base/'07-增量诊断').glob('20261214-v9ax-*')
t=c/'tests';sys.path.insert(0,str(t))
import run_v9ax_post_reboot_native as n
d=n.d;n.EV_NATIVE=e;n.CADENCE_DIR=e/'cadence';n.CADENCE_DIR.mkdir(exist_ok=True)
m=json.loads((c/'manifest.json').read_text())
def dump(name,data):(e/(name+'.json')).write_text(json.dumps(data,indent=2))
def check(tag):
 a=d.cmd_verify_post_reboot(Path('/'),check_runtime=True,expected_uuid=m['kernel']['module_uuid'])
 dump(tag,a)
 v=a['runtime_details'];print(datetime.datetime.now(),tag,a['install_status'],a['runtime_status'],v['wake_epoch'],n.sample_desktop(),flush=True)
 assert v['boot_session']=='403C243B-C0D8-4C1F-8DBA-F1221DB40FFF'
 assert a['runtime_status']==a['install_status']=='PASS'
def job(tag,args,extra={}):
 env=n.clean_native_env(extra)
 with (e/(tag+'.log')).open('w') as out:
  start=time.monotonic();p=sp.Popen(args,env=env,stdout=out,stderr=sp.STDOUT)
  try:rc=p.wait(timeout=210)
  except sp.TimeoutExpired:p.kill();p.wait();rc=-1
  end=time.monotonic()
 return dict(tag=tag,start=start,end=end,dt=end-start,rc=rc)
def common(rr):
 return max(0,min(x['end'] for x in rr)-max(x['start'] for x in rr))
def parallel(name,args):
 with cf.ThreadPoolExecutor(len(args)) as pool:
  rr=list(pool.map(lambda a:job(*a),args))
 out={'items':rr,'all':common(rr),'firstlast':common([rr[0],rr[-1]])}
 print(name,out,flush=True);dump(name,out)
 assert all(a['rc']==0 for a in rr)
def go():
 check('verify-in')
 u=n.V9AU_TESTS
 av=[u/'video',n.SAMPLES/'av1-4k-10bit.mp4','hardware']
 vt=[u/'vt_v2_v3_verify',n.NATIVE_H264,n.NATIVE_HEVC]
 for i in range(3):
  parallel('con'+str(i),[(f'mtl{i}',[u/'suite','--worker','8.0']),(f'av{i}',av,{'METAL_FIRST':'1'}),(f'vt{i}',vt)])
 parallel('four',[(f'four{i}',[u/'suite','--worker','5.0']) for i in range(4)])
 for i in range(3):
  assert job('cold'+str(i),[n.V9AW/'tests/test_p203_av1_cold','cold_query'])['rc']==0
 check('verify-con')
 for i,pair in enumerate(((0,1),(1,0),(1,0),(0,1),(0,1),(1,0))):
  for legacy in pair:
   tag=f'storm-{i}-{legacy}'
   j=job(tag,[t/'test_p105_iosurface_storm_ab','5'],{'V9MTL_LEGACY_MANAGED_SYNC':'1'} if legacy else {})
   print(tag,j['dt'],(e/(tag+'.log')).read_text().strip()[-240:],flush=True)
   assert j['rc']==0
   time.sleep(.5)
 check('verify-storm')
 for tag,cmd in [('rate',[n.V9AV_TESTS/'rate1080_v3']),('realistic',[n.V9AV_TESTS/'rate1080_realistic']),('size',[u/'v2_size']),('old-suite',[n.V9AW/'tests/p105_suite',e/'old-suite.csv'])]:
  j=job(tag,cmd);dump(tag,j);print(j,flush=True)
  check('verify-'+tag)
 for k in range(3):
  for mode in ([3,6] if k!=1 else [6,3]):
   tag=f'm{mode}-heavy-{k}'
   x=n.run_cadence_round(tag,mode,3 if mode==3 else 2,2,30.,'heavy',1.20,.40 if mode==6 else 0.)
   dump(tag,x)
  check('verify-heavy'+str(k))
if __name__=='__main__':
 try:go()
 finally:check('verify-out')
