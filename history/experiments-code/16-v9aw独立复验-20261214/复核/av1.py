import sys,json,os,subprocess as sp,datetime,re
from pathlib import Path
f=Path(__file__).resolve().parent;e=f.parent/'证据';repo=f.parents[1];base=repo/'07-增量诊断'
u,=base.glob('20261213-v9au-*/tests')
samp=base/'20261201-AV1硬解适配/05-AV1显示隔离/samples'
a=repo/'15-v9av独立验收-20261213/证据'
env={k:v for k,v in os.environ.items() if not k.startswith(('V9','DYLD_','METAL_FIRST'))}
env['K3502ZA_VT_FRAME_SHA256']='1'
def hashes(s):return [l.split()[-1] for l in s.splitlines() if l.startswith('frame_sha256 ')]
for key,n in [('av1-1080p-8bit',60),('av1-4k-10bit',15)]:
 prev=hashes((a/(key+'-1.txt')).read_text())
 for mode in [0,1]:
  options=dict(env)
  if mode:options['METAL_FIRST']='1'
  res=sp.run([u/'video',samp/(key+'.mp4'),'hardware'],text=True,stdout=sp.PIPE,stderr=sp.STDOUT,env=options,timeout=60)
  raw=res.stdout;(e/f'file-{key}-{mode}.txt').write_text(raw)
  print(datetime.datetime.now(),key,mode,res.returncode,raw.splitlines()[:3],len(hashes(raw)),hashes(raw)==prev,len(prev),'using_hw=yes' in raw,flush=True)
  assert 'metal_first='+str(mode) in raw
