from pathlib import Path
import subprocess as sp,datetime,sys,time,os,json,concurrent.futures
f=Path(__file__).resolve().parent;e=f.parent/'证据';base=f.parents[1]/'07-增量诊断'
c,=base.glob('20261213-v9aw-*');t=c/'tests';u,=base.glob('20261213-v9au-*/tests')
samp=base/'20261201-AV1硬解适配/05-AV1显示隔离/samples'
env={k:v for k,v in os.environ.items() if not k.startswith(('DYLD_','V9','REPEATS','METAL_FIRST'))}
def now():return datetime.datetime.now().astimezone().isoformat()
def snap(name):
 a=json.loads(sp.check_output([sys.executable,'-B',f/'live.py']))
 (e/(name+'.json')).write_text(json.dumps(a,indent=2))
 assert '10:37:51' in a['boot'] and a['gpu']['xe-rec-resets']==0 and a['gpu']['xe-wake-timeout-count']==0
def run(name,args,sec=90,**kw):
 st=time.time()
 p=sp.run(args,env={**env,**kw},text=True,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=sec)
 end=time.time()
 (e/(name+'.txt')).write_text(p.stdout)
 print(now(),name,p.returncode,round(end-st,3),flush=True)
 return dict(name=name,start=st,end=end,rc=p.returncode)
def monitor():
 for i in range(140):
  if (e/'after-hevc.json').is_file():return
  if i%3==0:
   z=sp.check_output(['ps','-axo','pcpu,rss,comm'],text=True)
   lines=[l.split()[:2]+[l.split('/')[-1]] for l in z.splitlines() if l.endswith(('/WindowServer','/com.apple.WebKit.GPU'))]
   with (e/'desktop.jsonl').open('a') as fp:print(json.dumps([now(),lines]),file=fp)
  time.sleep(10)
 raise RuntimeError('primary not complete')
if sys.argv[1]=='wait':monitor()
snap('extra-before')
r=run('res5',[t/'res_r15_check'],200,REPEATS='5')
snap('after-res5')
for i in range(1,4):
 for a in ('cold_decode','metal_preinit'):
  run(a+str(i),[t/'test_p203_av1_cold',a])
for mode in (0,1):
 for sample in ('av1-1080p-8bit','av1-4k-10bit'):
  run(sample+'-'+str(mode),[u/'video',samp/(sample+'.mp4'),'hardware'],METAL_FIRST=str(mode))
def loop_av1():
 rows=[]
 for i in range(20):
  rows.append(run('con-av1-'+str(i),[u/'video',samp/'av1-4k-10bit.mp4','hardware'],METAL_FIRST='1'))
  if time.time()>start+12:break
 return rows
lib=Path('/Library/GPUBundles/V9AV1')
start=time.time()
with concurrent.futures.ThreadPoolExecutor(3) as pool:
 work=pool.submit(run,'con-metal',[u/'suite','--worker','16'])
 av=pool.submit(loop_av1)
 vt=pool.submit(run,'con-vt',[u/'vt_v2_v3_verify',lib/'libv9h264enc.dylib',lib/'libv9hevcenc.dylib'])
 rows=[work.result(),vt.result(),*av.result()]
 print('overlap',sum(max(0,min(z['end'] for z in [*rows[:2],r])-max(z['start'] for z in [*rows[:2],r])) for r in rows[2:]))
 (e/'concurrency.json').write_text(json.dumps(rows,indent=2))
with concurrent.futures.ThreadPoolExecutor(4) as pool:
 a=list(pool.map(lambda i:run('four-'+str(i),[u/'suite','--worker','4']),range(4)))
 print('4 worker overlap',min(z['end'] for z in a)-max(z['start'] for z in a))
snap('extra-end')
