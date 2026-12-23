import json,hashlib,subprocess as sp,difflib,shutil,tempfile,re,collections
from pathlib import Path
root=next(Path('..').glob('44-*'))/'候选'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def inventory(d):return {str(p.relative_to(d)):sha(p) for p in d.rglob('*') if p.is_file()}
def warnings(p):
    return collections.Counter(re.sub(r'^.*?/([^/]+?):\d+:\d+: warning:',r'\1:',line) for row in json.loads(p.read_text()) for line in row['stderr'].splitlines() if ': warning: ' in line)
k=Path('候选/kernel-v9bf3')
m=Path('候选/metal-v431')
for src,dst,name in [(root/'metal-v430',m,'v430-to-v431'),(root/'kernel-v9bf',k,'v9bf2-to-v9bf3')]:
    a=src/'source'
    b=dst/'source'
    diff=[]
    assert set(inventory(a))==set(inventory(b))
    for f,h in sorted(inventory(b).items()):
        if sha(a/f)!=h:
            diff.extend(difflib.unified_diff((a/f).read_text().splitlines(True),(b/f).read_text().splitlines(True),'a/'+f,'b/'+f))
    p=dst/(name+'.diff')
    p.write_text(''.join(diff))
    with tempfile.TemporaryDirectory() as t:
        tmp=shutil.copytree(a,Path(t)/'source')
        sp.run(['patch','-s','-p1','-F','0','-i',p.resolve()],cwd=tmp,check=True)
        assert inventory(tmp)==inventory(b)
        sp.run(['patch','-s','-R','-p1','-F','0','-i',p.resolve()],cwd=tmp,check=True)
        assert inventory(tmp)==inventory(a)
    print('roundtrip PASS',p,len(inventory(b)))
base=k/'candidate-build'
j=json.loads((base/'result.json').read_text())
assert inventory(k/'source')==json.loads((base/'source-manifest-compiled.json').read_text())
w=warnings(base/'log.json')
assert w==warnings(root/'kernel-v9bf/candidate-build-v2/log.json')
print('warning groups unchanged',sum(w.values()))
kernel=next(base.glob('*.kext'))
binary=kernel/'Contents/MacOS/NootedGreen'
assert j['sha256']==sha(binary) and j['module_uuid'] in sp.check_output(['dwarfdump','-u',binary],text=True)
lib=m/'libv9mtlinitfix.dylib'
old=Path('回退/libv9mtlinitfix-v430.dylib')
system=Path('/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib')
assert sha(old)==sha(system)==sha(root/'metal-v430'/lib.name)=='7ad324a68052e4b9a95c3e530dbdd8e456c26073e1550136f79859a5b5ac7557'
assert inventory(next(Path('回退').glob('*.kext')))==inventory(next((root/'kernel-v9bf/candidate-build-v2').glob('*.kext')))
for p in [lib,kernel,old,next(Path('回退').glob('*.kext'))]:
    sp.run(['codesign','--verify','--deep','--strict',p],check=True)
def symbols(p):return sorted(sp.check_output(['nm','-gUj',p],text=True).splitlines())
assert symbols(old)==symbols(lib) and len(symbols(old))==19
for p in [lib,binary,system]:
    print(sha(p),sp.check_output(['dwarfdump','-u',p],text=True).strip())
print('19 exports verified, signatures valid, originals intact')
