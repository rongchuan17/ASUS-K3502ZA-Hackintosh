from pathlib import Path
import subprocess as sp,os,sys,re,json,hashlib
from fractions import Fraction
f=Path(__file__).resolve().parent
e=f.parent/'证据'
z=Path(sys.argv[1])
av=f.parents[1]/'07-增量诊断/20261201-AV1硬解适配'
samples,=av.glob('05-*/samples')
if sys.argv[2]=='build':
 s=(av/'vt_probe.m').read_text()
 s=s[:s.index('typedef void (*VulkanFunction)')]+s[s.index('static BOOL hashFrame'):]
 s=s[:s.index('        if (argc == 5')]+s[s.index('        VTRegisterSupplementalVideoDecoder'):]
 s='#import <Metal/Metal.h>\n'+s.replace('        setvbuf','''        id<MTLDevice> dev = getenv("METAL_FIRST") ? MTLCreateSystemDefaultDevice() : nil;
        printf("metal_first=%d\\n",dev!=nil);
        setvbuf''')
 (f/'video.m').write_text(s)
 sp.run(['clang','-O2','-fobjc-arc','-Wno-deprecated-declarations',f/'video.m','-o',z/'video']+sum([['-framework',v] for v in 'Foundation AVFoundation VideoToolbox CoreVideo CoreMedia Metal'.split()],[]),check=True)
 sys.exit()
rows=[]
for name in ['h264-1080p-8bit','vp9-1080p-8bit','av1-1080p-8bit','av1-1080p-10bit','av1-4k-8bit','av1-4k-10bit']:
 for warm in ([0,1] if name=='av1-1080p-8bit' else [1]):
  env=dict(os.environ,K3502ZA_VT_FRAME_SHA256='1')
  if warm:env['METAL_FIRST']='1'
  fn=samples/(name+'.mp4')
  ref=samples/(name+'.software.framehash')
  expected=[l.split()[-1] for l in ref.read_text().splitlines() if l.startswith('0,')]
  rp=sp.run([z/'video',fn,'hardware'],text=True,stdout=sp.PIPE,stderr=sp.STDOUT,env=env,timeout=55)
  (e/(name+'-'+str(warm)+'.txt')).write_text(rp.stdout)
  result=re.findall(r'frame_sha256 pts=(-?\d+/\d+) ([a-f0-9]{64})',rp.stdout)
  ordered=sorted(result,key=lambda v:Fraction(v[0]))
  hashes=[v[1] for v in ordered]
  row=dict(name=name,warm=warm,rc=rp.returncode,reference=len(expected),frames=len(hashes),unique_pts=len(set(Fraction(v[0]) for v in result)),matches=sum(i==j for i,j in zip(expected,hashes)),equal=expected==hashes,hardware='using_hw=yes' in rp.stdout,fmt=re.findall('first_frame_format=(\\w+)',rp.stdout),input_sha=hashlib.sha256(fn.read_bytes()).hexdigest(),ref_sha=hashlib.sha256(ref.read_bytes()).hexdigest())
  rows.append(row);print(name,warm,rp.returncode,row['matches'],len(expected),row['hardware'],row['fmt'],flush=True)
  (e/'video.json').write_text(json.dumps(rows,indent=2))
