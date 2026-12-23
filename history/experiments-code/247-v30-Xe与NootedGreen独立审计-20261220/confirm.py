from pathlib import Path as P
import os,json,hashlib,subprocess,runpy,ast,struct,collections
d=P(__file__).resolve().parent
os.chdir(d.parent)
def one(pat):return next(P().glob(pat))
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
b=one('01-*')
for pattern in ['07-*/20261202-2140*/lib*.dylib','239-*/build/libCLVMIGCPlugin.dylib']:
    for p in P().glob(pattern):
        other=P('/Library/GPUBundles')/('V9AV1' if pattern.startswith('07') else 'XeOpenCL')/p.name
        def parts(p):
            f=p.read_bytes()
            assert f[:4]==b'\xcf\xfa\xed\xfe'
            n=struct.unpack_from('<I',f,16)[0]
            pos=32
            sections={}
            for i in range(n):
                op,length=struct.unpack_from('<II',f,pos)
                if op==0x19:
                    for j in range(struct.unpack_from('<I',f,pos+64)[0]):
                        name,seg,va,size,off=struct.unpack_from('<16s16sQQI',f,pos+72+j*80)
                        if off and size:
                            sections[(seg.strip(b'\0'),name.strip(b'\0'))]=hashlib.sha256(f[off:off+size]).hexdigest()
                pos+=length
            return sections
        a,c=parts(p),parts(other)
        print(p,sha(p),sha(other))
        print('sections',len(a),len(c),'changed',[x for x in a.keys()|c.keys() if a.get(x)!=c.get(x)],'text equal',a.get((b'__TEXT',b'__text'))==c[(b'__TEXT',b'__text')])
        for z in (p,other):print(subprocess.check_output(['dwarfdump','--uuid',z],text=True).split(' (')[0])
s=one('246-*/kernel/source')
m={str(p.relative_to(s)):sha(p) for p in s.rglob('*') if p.is_file()}
res=json.loads((s.parent/'candidate-build/result.json').read_text())
print('manifest',len(m),m==json.loads((s.parent/'candidate-build/source-manifest-compiled.json').read_text()))
print('v30 metadata',res['source_manifest_sha256'],hashlib.sha256(json.dumps(m,sort_keys=True,separators=(',',':')).encode()).hexdigest())
for path in [one('246-*/userland/source'),one('238-*/source'),one('239-*/source'),one('244-*/source')]:
    for f in path.iterdir():
        if f.is_file():print(sha(f),f)
extra=ast.literal_eval(next(l for l in (d/'check.log').read_text().splitlines() if l.startswith('extra /Library/GPUBundles ')).split(' ',2)[2])
print('extras',len(extra),'nonhidden', [k for k in extra if not any(x.startswith('.') for x in k.split('/'))][:20])
print('config literal delta only',(b/'EFI/OC/config.before-gvafix-20261220.plist').read_bytes().replace(b'NootedGreenK3502ZAV28OrphanCap.kext',b'NootedGreenK3502ZAV29GvaFix.kext')==(b/'EFI/OC/config.plist').read_bytes())
print('simulation with archive rollback pair instead of moving REF paths',flush=True)
scope=runpy.run_path(str(one('246-*/userland/deploy/deploy_userland_v410.py')))
sim=scope['simulate']
for name in ['REF_AUTO','REF_HDR']:
    sim.__globals__[name]=(b/'回退/Userland-v29'/scope[name].name).resolve()
sim()
