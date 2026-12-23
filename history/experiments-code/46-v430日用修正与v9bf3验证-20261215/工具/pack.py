from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from hashlib import sha256
import subprocess,tempfile
root=Path('K3502ZA-v4.31-独立修正版')
files=sorted(p for p in Path('.').rglob('*') if p.is_file() and p.parts[0] in {'候选','回退','报告.md','证据','工具','初测','复测'} and p.name!='.DS_Store' and 'objects' not in p.parts and not (p.parts[0] in ('初测','复测') and p.suffix=='.dylib'))
def digest(p):return sha256(p.read_bytes()).hexdigest()
with ZipFile(str(root)+'.zip','x',ZIP_DEFLATED,compresslevel=8) as z:
    for p in files:z.write(p,str(root/p))
    z.writestr(str(root/'SHA256SUMS.txt'),''.join(f'{digest(p)}  {p}\n' for p in files))
with ZipFile(str(root)+'.zip') as z:
    assert z.testzip()==None
    for p in files:assert z.read(str(root/p))==p.read_bytes()
with tempfile.TemporaryDirectory() as d:
    subprocess.run(['unzip','-qq',str(root)+'.zip','-d',d],check=True)
    base=Path(d)/root
    for p in (base/'候选/metal-v431/libv9mtlinitfix.dylib',next((base/'候选/kernel-v9bf3/candidate-build').glob('*.kext'))):
        subprocess.run(['codesign','--verify','--strict','--deep',p],check=True)
    subprocess.run(['shasum','-a','256','-c','SHA256SUMS.txt'],cwd=base,check=True,stdout=subprocess.DEVNULL)
print(len(files),'files in ZIP, integrity and signatures verified')
