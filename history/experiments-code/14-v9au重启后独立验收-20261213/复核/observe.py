import datetime as dt,subprocess as sp,sys,time,json,plistlib,re
def cmd(*args):return sp.check_output(args,timeout=10)
def get():
 now=time.monotonic()
 names=['WindowServer','kernel_task','MTLCompilerService','VTDecoderXPCService','VTEncoderXPCService','IPMenuBar','corebrightnessd','mds_stores','com.apple.WebKit.GPU']
 process={}
 for l in cmd('ps','-axo','pid,time,rss,comm').decode().splitlines():
  x=l.split(None,3)
  if len(x)!=4:continue
  n=x[-1].split('/')[-1].strip('()')
  if n not in names:continue
  val=0
  for part in x[1].split(':'):val=val*60+float(part)
  process[x[0]]=[n,round(val,3),int(x[2])]
 d=plistlib.loads(cmd('ioreg','-a','-l','-r','-n','IntelAccelerator'))[0]
 stats={k:v for k,v in d.get('PerformanceStatistics',{}).items() if isinstance(v,(int,float)) and re.search('utilization|freq|waittime|gpu|flipcount|swapcount|context.*count|bytespersample|vram.*bytes',k,re.I)}
 xe={k:v for k,v in d.items() if k.startswith('xe-') and type(v) in [int,bool] and re.search('single-el-blocks|async-ccs-defers|fwack-(pending|reused)|timeout|resets|reset-diag|rc6|frequency|perf-',k)}
 return dict(when=dt.datetime.now().astimezone().isoformat(),t=round(now,6),sample_ms=round((time.monotonic()-now)*1e3,3),proc=process,stats=stats,xe=xe)
start=time.monotonic()
for n in range(int(sys.argv[1])):
 time.sleep(max(0,start+n*float(sys.argv[2])-time.monotonic()))
 print(json.dumps(get(),separators=(',',':')),flush=True)
