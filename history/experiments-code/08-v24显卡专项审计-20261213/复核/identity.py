from pathlib import Path
import hashlib,json,plistlib,subprocess as sp
root=Path(__file__).resolve().parents[2]
b=root/'01-当前已验证基线'
d=root/'07-增量诊断'
v,=d.glob('20261213-*黑场保持修复-v2')
am,=d.glob('20261211-1633*/source')
ar,=d.glob('20261212-v9ar-四*/source')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def files(p):return {str(f.relative_to(p)):sha(f) for f in p.rglob('*') if f.is_file() and f.name!='.DS_Store'}
def compare(x,y):
    return sorted(k for k in x.keys()|y.keys() if x.get(k)!=y.get(k))
k=v/'candidate-build'
s=files(v/'source')
profile=json.loads((k/'result.json').read_text())
cfg=b/'EFI/OC/config.plist'
active=[i['BundlePath'] for i in plistlib.loads(cfg.read_bytes())['Kernel']['Add'] if i['Enabled']]
print('config',sha(cfg),'enabled',len(active),[i for i in active if 'Green' in i])
for p in [k,b/'EFI/OC/Kexts']:
    f,=p.glob('*ShutdownFixV2.kext/Contents/MacOS/NootedGreen')
    print(f.relative_to(root),sha(f),'matches build',sha(f)==profile['sha256'])
print('source files',len(s),'manifest sha match',hashlib.sha256(json.dumps(s,sort_keys=True,separators=(',',':')).encode()).hexdigest()==profile['source_manifest_sha256'])
for p in sorted(k.glob('source-manifest*.json')):print(p.name,compare(s,json.loads(p.read_text())))
for other in (am,ar):print(other.parent.name,'delta vs v24',compare(s,files(other)))
for p in sorted((b/'系统安装文件/Library/Extensions').glob('AppleIntel*')):
    real=Path('/Library/Extensions')/p.name
    print(real,len(files(p)),'delta',compare(files(p),files(real)))
    if p.suffix=='.kext':
        f=real/'Contents/MacOS'/p.stem
        print(sha(f),sp.check_output(['dwarfdump','--uuid',f],text=True).strip())
for pat in ('20261211-1719*/libv9mtl*.dylib','20261211-1837*/libv9hdr*.dylib','20261211-1901*/libxedrv.dylib','20261211-2129*/k3502za-*-*'):
    for p in d.glob(pat):
        if not p.is_file():continue
        q,=[f for f in Path('/Library/GPUBundles').rglob(p.name) if not any(i.startswith('.') for i in f.parts)] if p.suffix=='.dylib' else [Path('/usr/local/libexec')/p.name]
        print(q,sha(q),'build match',sha(p)==sha(q))
for pat in ('20261211-1719*/source/*','20261211-1837*/source/*','20261211-1901*/source/*v21*','20261211-2129*/source/*','20261211-1425*/v19_full_stress.mm'):
    for p in d.glob(pat): print(sha(p),p.relative_to(root))
