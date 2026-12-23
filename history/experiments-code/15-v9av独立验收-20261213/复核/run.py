from pathlib import Path
import json,datetime,time,sys,os,subprocess as sp
f=Path(__file__).resolve().parent;e=f.parent/'证据';z=Path(sys.argv[1])
groups={'enc':"""rate1080_v3
rate1080_realistic
rate1080
vt_v2_v3_verify
encode
rate
rate rate-reverse 0 reverse
rate rate-simple 1""",'base': '''avonly avonly1
avonly avonly2
avonly avonly3
controls cold1
controls cold2
controls cold3
controls warm metal depth
depth_cases.py depth-suite
stencil st65 --size 65 --d32s8
stencil st257 --size 257 --d32s8
stencil stLoad --size 65 --d32s8 --load-pass
stencil stSplit --size 65 --d32s8 --split-stencil-clear
copy
test_v411_clear_extended
test_v411_resources_extended
test_v410_sync_edges
test_v24_mipmap_full
test_xedrv_v23_plateau
v46_hdr10_dualq
test_hdr10_xq_syphon_v46
surfaces
edges
draw
draw triangle triangle
prefill
red
black
mipcheck
managed
graphics
graphics resolve resolve
dispatch''','video':'''video.py decode
planes.py planes
vt_v2_v3_verify
v2_sustained_60s
encode
rate
rate rate-simple 1
rate rate-reverse 0 reverse
size
qp qp0
qp qp1 1
qp qp2 2''','multi':'''guard49
suite'''}
env={k:v for k,v in os.environ.items() if not k.startswith(('V9','DYLD_','METAL_FIRST'))}
env.update(V9ENC_REQUIRE_V3='1',V9MTL_STATS_PATH='/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib',V9HDR10_STATS_PATH='/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib')
for group in sys.argv[2:]:
 for item in groups.get(group,group).splitlines()+['live.py after-'+group.split()[0]]:
  binary,*args=item.split();name=args.pop(0) if args else binary
  cmd=[z/binary,*args] if not binary.endswith('.py') else [sys.executable,'-B',f/binary,z,'test']
  t=time.monotonic()
  with (e/(name+('.json' if binary=='live.py' else '.txt'))).open('w') as log:
   try:rc=sp.run(cmd,env=env,stdout=log,stderr=sp.STDOUT,timeout=300).returncode
   except (OSError,sp.TimeoutExpired) as ex:rc=999;print(ex,file=log)
  line=f'{datetime.datetime.now().isoformat()} {name} {rc} {time.monotonic()-t:.3f}s {item}'
  print(line,flush=True)
  with (e/'runs.txt').open('a') as fp:print(line,file=fp)
  if rc<0:sys.exit(3)
