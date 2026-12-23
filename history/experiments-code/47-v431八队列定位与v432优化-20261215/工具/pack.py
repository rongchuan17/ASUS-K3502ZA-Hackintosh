from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from hashlib import sha256
import subprocess as sp,tempfile,re
root=Path('K3502ZA-v4.30.1-v4.32')
out=root.with_suffix('.32.zip')
def files():
    return sorted(p for p in Path('.').rglob('*') if p.is_file() and p.name not in (out.name,'SHA256SUMS.txt','.DS_Store'))
def sums(ps):
    return ''.join(sha256(p.read_bytes()).hexdigest()+'  '+str(p)+'\n' for p in ps)
chosen=[p for p in files() if p.parts[0]!='诊断' and p.name not in ['matched.py','test-build.log','first-tests.txt','build1.log','heap.txt','storage.txt'] and not (p.parts[0]=='证据' and len(p.parts)>1 and p.parts[1] in ('heap','storage'))]
with ZipFile(out,'x',ZIP_DEFLATED,compresslevel=6) as z:
    for p in chosen:z.write(p,str(root/p))
    z.writestr(str(root/'SHA256SUMS.txt'),sums(chosen))
with tempfile.TemporaryDirectory() as d:
    sp.run(['unzip','-qq',out,'-d',d],check=True)
    dest=Path(d)/root
    for p in re.findall(r'\]\(([^)]+)\)',(dest/'报告.md').read_text()):assert (dest/p).exists(),p
    for p in ['候选','日用候选']:
        sp.run(['codesign','--verify','--strict',dest/p/'libv9mtlinitfix.dylib'],check=True)
    sp.run(['shasum','-a','256','-c','SHA256SUMS.txt'],cwd=dest,check=True,stdout=sp.DEVNULL)
Path('SHA256SUMS.txt').write_text(sums(files()+[out]))
sp.run(['shasum','-a','256','-c','SHA256SUMS.txt'],check=True,stdout=sp.DEVNULL)
print('PASS',out,len(chosen),sha256(out.read_bytes()).hexdigest())
