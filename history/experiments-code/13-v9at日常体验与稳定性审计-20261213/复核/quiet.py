import subprocess as sp,time,datetime,json
def snap():
 proc={}
 for line in sp.check_output(['ps','-axo','pid,time,rss,comm'],text=True).splitlines():
  a=line.split(None,3)
  if len(a)!=4:continue
  n=a[3].split('/')[-1]
  if n not in ['WindowServer','IPMenuBar','corebrightnessd','com.apple.WebKit.GPU','mds_stores','MTLCompilerService','VTDecoderXPCService']:continue
  t=0
  for v in a[1].split(':'):t=t*60+float(v)
  proc[a[0]]=[n,round(t,3),int(a[2])]
 return dict(when=datetime.datetime.now().astimezone().isoformat(),t=time.monotonic(),proc=proc)
print(json.dumps(snap()),flush=True);time.sleep(30);print(json.dumps(snap()),flush=True)
