from pathlib import Path
import subprocess as sp,hashlib,json
def sha(b):return hashlib.sha256(b).hexdigest()
def manifest(p):return {str(x.relative_to(p)):sha(x.read_bytes()) for x in p.rglob('*') if x.is_file()}
a=next(Path('回退').glob('*.bundle'));b=next(Path('stage').glob('*.bundle'))
m,n=manifest(a),manifest(b)
assert set(m)==set(n)
for k in m:
 if m[k]!=n[k]:print(k,n[k])
exe='Contents/MacOS/AppleIntelTGLGraphicsMTLDriver'
assert {k for k in m if m[k]!=n[k]}<={exe,'Contents/MacOS/libxedrv.dylib','Contents/_CodeSignature/CodeResources'}
def code(p):return sp.check_output(['otool','-s','__TEXT','__text',p/exe]).splitlines()[1:]
x=code(a);assert len(x)>100 and x==code(b)
print('text',len(x),'new bundle',sha(json.dumps(n,sort_keys=True).encode()),'old bundle',sha(json.dumps(m,sort_keys=True).encode()))
