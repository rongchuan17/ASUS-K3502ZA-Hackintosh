from pathlib import Path as P
import hashlib,json,subprocess,plistlib,datetime,os
os.chdir(P(__file__).resolve().parents[1])
def one(p):
    a=list(P().glob(p))
    assert len(a)==1,a
    return a[0]
b=one('01-*')
s=one('07-*/20261220-2212-*v30*')
v=one('07-*/20261220-0126-*v29*')
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''): h.update(chunk)
    return h.hexdigest()
def manifest(f):
    return {r:h for h,r in (l.split(maxsplit=1) for l in f.read_text().splitlines() if l.strip())}
def check(d,f):
    m=manifest(d/f)
    bad=[r for r,h in m.items() if not (d/r).is_file() or sha(d/r)!=h]
    print(d.name,f,len(m),'bad',bad)
    if f.startswith('全量'):
        print('extra',sorted(str(p.relative_to(d)) for p in d.rglob('*') if p.is_file() and str(p.relative_to(d)) not in m))
print(datetime.datetime.now().astimezone().isoformat())
for d in (b,s,v):
    for f in ['全量SHA256SUMS.txt','SHA256SUMS.txt']: check(d,f)
for n in (238,239,244,245,246):check(one(str(n)+'-*'),'SHA256SUMS')
a,c=[manifest(d/'全量SHA256SUMS.txt') for d in (b,v)]
print('same v30 manifests',all(sha(b/f)==sha(s/f) for f in ['全量SHA256SUMS.txt','SHA256SUMS.txt']))
for key in sorted(set(a)|set(c)):
    if a.get(key)!=c.get(key): print('+' if key not in c else '-' if key not in a else '*',key)
def config(d):return plistlib.loads((d/'EFI/OC/config.plist').read_bytes())
cur,prev=config(b),config(v)
for i,x in enumerate(cur['Kernel']['Add']):
    if 'NootedGreen' in x['BundlePath'] and x['Enabled']:
        print(i,x['BundlePath'],prev['Kernel']['Add'][i]['BundlePath'])
        prev['Kernel']['Add'][i]['BundlePath']=x['BundlePath']
print('rest equal',cur==prev)
for p in (b/'回退').glob('*v29*/**/*'):
    if p.is_file():
        print('rollback',p.name,[k for k,h in c.items() if h==sha(p)][:3])
xe=one('07-*/20261208-1352-*')
m=json.loads((b/'工具/gpu-files.json').read_text())
m.update(manifest(xe/'xe_bundle_SHA256SUMS.txt'))
g=P('/Library/GPUBundles')
for source in (True,False):
    root=b/'系统安装文件/Library/GPUBundles' if source else g
    other=xe if source else P('/System/Library/Caches')
    bad=[]
    for r,h in m.items():
        p=(other if r.startswith('xe.bundle/') else root)/r
        if not p.is_file() or sha(p)!=h: bad.append(r)
    print('source' if source else 'live',len(m),'bad',bad)
    for d in [root,other/'xe.bundle']:
        print('extra',d,[str(p.relative_to(d)) for p in d.rglob('*') if p.is_file() and str(p.relative_to(d if d==root else other)) not in m])
for p in sorted([*g.glob('*/*.dylib'),*g.glob('*.bundle'),*g.glob('*.bundle/Contents/MacOS/libxedrv*'),one('01-*/EFI/OC/Kexts/*V29GvaFix.kext'),P('/System/Library/Caches/xe.bundle')]):
    r=subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',p],capture_output=True,text=True)
    print('sign',str(p),r.returncode,r.stderr.strip()[:220])
    if p.is_file():print(' ',p.stat().st_size,sha(p),subprocess.getoutput('dwarfdump --uuid '+str(p)).split(' (')[0])
for pat in ('238-*/build/**/libxedrv*.dylib','239-*/build/**/libCLVM*.dylib','244-*/lib*.dylib','246-*/userland/build/*.dylib','246-*/kernel/candidate-build/**/NootedGreen','07-*/20261213-v9av*/userland-v9h264enc-v3/**/libv9h264enc.dylib','07-*/20261213-v9aw*/userland-v9hevcenc-v4/**/libv9hevcenc.dylib'):
    for p in P().glob(pat):print('match',p,[k for k,h in a.items() if h==sha(p)])
