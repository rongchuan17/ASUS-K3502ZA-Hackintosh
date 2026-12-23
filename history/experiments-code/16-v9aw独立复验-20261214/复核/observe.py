from pathlib import Path
import datetime,sys,time,plistlib,subprocess as sp,json,re
f=Path(__file__).resolve().parent;e=f.parent/'证据'
def get(*argv):return sp.check_output(argv,timeout=15,text=True)
def point():
 d=plistlib.loads(sp.check_output(['ioreg','-a','-l','-r','-n','IntelAccelerator'],timeout=15))
 if isinstance(d,list):d=d[0]
 keys='rate|freq|clocks?|busy|^xe-perf-|^xe-rec-resets|^xe-fwack-max|^xe-gpu-reset|^xe-csb-sem|^xe-.*timeout|^xe-plane|^xe-wake-epoch|^xe-rcs-single-el-blocks'
 vals={k:v for k,v in d.items() if type(v) in (int,float) and re.search(keys,k,re.I)}
 perf={k:v for k,v in d.get('PerformanceStatistics',{}).items() if type(v) in (int,float) and re.search(r'utilization|clock|frequency|in use|busy|active',k,re.I)}
 ps=get('ps','-axo','pcpu,rss,comm').splitlines()[1:]
 procs={};all_cpu=[]
 for l in ps:
  a=l.split(maxsplit=2)
  if len(a)!=3:continue
  cpu,rss,exe=a;name=Path(exe).name
  if name in ('WindowServer','kernel_task','com.apple.WebKit.GPU','VTDecoderXPCService','VTEncoderXPCService','p105_suite','rate1080_v3','rate1080_realistic','vt_v2_v3_verify','suite','v2_size','v2_qp','video'):
   procs.setdefault(name,[]).append([float(cpu),int(rss)])
  all_cpu.append(float(cpu))
 vm={k:int(v) for k,v in re.findall(r'^([\w ()]+):\s*(\d+)\.',get('vm_stat'),re.M) if 'pageout' in k.lower() or 'swap' in k.lower() or 'free' in k.lower() or 'compressor' in k.lower()}
 return dict(wall=datetime.datetime.now().isoformat(),xe=vals,perf=perf,cpu_sum=round(sum(all_cpu),1),graphics=procs,vm=vm,therm=get('pmset','-g','therm').strip(),batt=get('pmset','-g','batt').splitlines()[0])
for n in range(100):
 z=point()
 with (e/'observe.jsonl').open('a') as fp:print(json.dumps(z),file=fp)
 if (e/'finish.txt').exists():break
 time.sleep(20)
