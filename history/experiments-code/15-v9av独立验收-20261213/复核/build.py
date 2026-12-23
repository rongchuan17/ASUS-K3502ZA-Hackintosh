from pathlib import Path
import sys,subprocess as sp,concurrent.futures as cf,re
f=Path(__file__).resolve().parent
root=f.parents[1]
z=Path(sys.argv[1]); z.mkdir(exist_ok=True,parents=True)
c,=(root/'07-增量诊断').glob('20261213-v9au-*')
src={}
for p,names in [('11-','depth controls avonly edges draw prefill red black surfaces video'),('12-','encode rate size qp planes mipcheck managed graphics dispatch'),('13-','gpuload present preview'),('tests','test_v411_clear_extended test_v411_resources_extended test_v24_mipmap_full v46_hdr10_dualq test_v410_sync_edges test_xedrv_v23_plateau guard49 suite pace fixed vt_v2_v3_verify v2_sustained_60s test_hdr10_xq_syphon_v46'),('diag-d1-cadence','cadence_probe')]:
 folder=next(root.glob(p+'*'))/'复核' if p.endswith('-') else c/p
 for n in names.split():
  fp=next(folder.glob(n+'.m*'))
  src[n.replace('clean_','')]=fp
av,=(root/'07-增量诊断').glob('20261213-v9av-*')
for n in 'depth stencil test_v411_clear_extended test_v411_resources_extended test_v24_mipmap_full test_v410_sync_edges rate1080_realistic rate1080_v3'.split():
 src[n]=next((av/'tests').glob(n+'.m*'))
for n in 'rate1080 copy'.split():src[n]=f/(n+'.m')
src['cadence_probe_v2']=av/'diag-d1-cadence-v2/cadence_probe_v2.m'
def build(item):
 n,fp=item
 if len(sys.argv)>2 and n not in sys.argv[2:]:return
 data=fp.read_text()
 if n in ("rate","size","qp"):data=data.replace("if(test==4&&i==15)change=prop(s,K(MaxKeyFrameInterval),@5);","")
 if n.startswith('test_xe'):
  lib='AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv' if 'xe' in n or 'mipmap' in n else 'V9AV1/libv9mtlinitfix'
  data=data.replace('dlsym(RTLD_DEFAULT,',f'dlsym(dlopen("/Library/GPUBundles/{lib}.dylib",RTLD_NOLOAD|RTLD_LAZY),')
 if n.startswith(('vt_v2','v2_sus')):
  data=re.sub(r'        if \(argc < 3\).*\n','',data)
  data=data[:data.index('        void *h264 = dlopen')]+data[data.index('        int '+('fails' if n.startswith('vt') else 'rc')+' = 0;',data.index('int main(')):]
 if data!=fp.read_text():
  fp=f/fp.name;fp.write_text(data)
 fw='Foundation Metal QuartzCore CoreVideo CoreMedia AVFoundation VideoToolbox AppKit IOSurface CoreImage OpenGL Accelerate CoreGraphics IOKit'
 if n=='avonly':fw='Foundation VideoToolbox'
 cmd=(['clang++','-std=c++17'] if fp.suffix=='.mm' else ['clang'])+['-O2','-fobjc-arc','-Wno-deprecated-declarations',str(fp),'-o',str(z/n)]+sum([['-framework',v] for v in fw.split()],[])
 p=sp.run(cmd,capture_output=True,text=True)
 print(n,p.returncode,p.stderr[:600] if p.returncode else '',flush=True)
with cf.ThreadPoolExecutor(3) as pool:list(pool.map(build,src.items()))