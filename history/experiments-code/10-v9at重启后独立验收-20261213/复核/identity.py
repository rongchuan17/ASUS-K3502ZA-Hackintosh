from pathlib import Path
import json,hashlib,subprocess,re,plistlib
root=Path(__file__).resolve().parents[2]
d=root/'07-增量诊断'
prev=d/'20261213-v24-四项核心与性能修复候选'
c=d/'20261213-v9at-独立验收深化修复候选'
m=c/'userland-v9mtlinitfix-v410'
x=c/'userland-libxedrv-v23'
k=c/'kernel-v9at'
dep=k/'deployment'
old=root/'01-当前已验证基线/系统安装文件/Library/GPUBundles'
live=Path('/Library/GPUBundles')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def check(tag,val):
 print(tag,'OK' if val else 'MISMATCH')
def out(*cmd):return subprocess.check_output(cmd,text=True)
def text_hash(p):
 h=out('otool','-l',p)
 size,offset=re.search(r'sectname __text\s+segname __TEXT\s+addr \S+\s+size (\S+)\s+offset (\d+)',h).groups()
 return hashlib.sha256(p.read_bytes()[int(offset):int(offset)+int(size,0)]).hexdigest()
bundle='AppleIntelTGLGraphicsMTLDriver.bundle'
previous=load(prev/'live-install-verify.json')['live_hashes']
for path,ref in previous.items():
 h=sha(m/Path(path).name) if 'mtlinitfix' in path else sha(x/Path(path).name) if 'libxedrv' in path else ref
 p=Path(path)
 print(path,sha(p))
 check('installed hash',sha(p)==h)
 check('signature',subprocess.run(['codesign','--verify','--strict',p]).returncode==0)
 rb=(m/'rollback'/p.name if p.name.startswith('libv9mtl') else x/'backup-bundle'/p.relative_to(live) if p.name=='libxedrv.dylib' else p)
 print('restore',sha(rb),'v24',sha(old/p.relative_to(live)))
 check('matches previous installed file',sha(rb)==ref)
 if p.name.startswith('libv9mtl'): check('dependencies',out('otool','-L',p).splitlines()[1:]==out('otool','-L',rb).splitlines()[1:])
check('bundle signature',subprocess.run(['codesign','--verify','--deep','--strict',live/bundle]).returncode==0)
rel=Path(bundle)/'Contents/MacOS/AppleIntelTGLGraphicsMTLDriver'
print('MTL __text',text_hash(live/rel))
check('MTL __text vs v24 and backup',text_hash(live/rel)==text_hash(old/rel)==text_hash(x/'backup-bundle'/rel))
gva,=d.glob('20261211-1901*/source')
def policy(p):
 b=p.read_bytes()
 i=b.index(b'static void asus_install_gva_policy(void) {')
 return b[i:b.index(b'\n}\n',i)+2]
check('GVA header',sha(x/'source/asus_gva_control.h')==sha(gva/'asus_gva_control.h'))
check('GVA policy',policy(x/'source/libxedrv_v23.m')==policy(gva/'libxedrv_v21.m'))
build=k/'candidate-build'
info=load(build/'result.json')
src={str(p.relative_to(k/'source')):sha(p) for p in (k/'source').rglob('*') if p.is_file()}
print('kernel sources',len(src))
for fn in info['source_manifests']:check(fn,load(build/fn)==src)
check('manifest digest',hashlib.sha256(json.dumps(src,sort_keys=True,separators=(',',':')).encode()).hexdigest()==info['source_manifest_sha256'])
receipt=load(next(dep.glob('apply-*.json')))
for path,h in load(dep/'bundle-manifest.json').items():check(path,sha(build/receipt['active_graphics']/path)==h)
l,r=[dep/('config.'+i+'.plist') for i in ('v24','candidate')]
check('deployment plist hashes',sha(prev/'kernel-v9as/deployment/config.candidate.plist')==receipt['before_sha256'] and sha(l)==sha(root/'01-当前已验证基线/EFI/OC/config.plist') and sha(r)==receipt['after_sha256'])
a,b=[plistlib.loads(i.read_bytes()) for i in [l,r]]
print('config changes',[(n,ab['BundlePath'],bb['BundlePath'],[t for t in bb if ab.get(t)!=bb[t]]) for n,(ab,bb) in enumerate(zip(a['Kernel']['Add'],b['Kernel']['Add'])) if ab!=bb])
print('boot arg count',len(next(v['boot-args'] for v in b['NVRAM']['Add'].values() if 'boot-args' in v).split()))
a['Kernel']['Add']=b['Kernel']['Add']
check('outside Kernel/Add unchanged',a==b)
