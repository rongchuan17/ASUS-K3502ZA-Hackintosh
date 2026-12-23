from pathlib import Path
import zipfile,hashlib,re,subprocess as sp,tempfile
w=Path(__file__).resolve().parents[1]
name='K3502ZA-v9bf2-CSB3'
dest=w/(name+'.zip')
def digest(b):return hashlib.sha256(b).hexdigest()
def sums(fs):return ''.join(digest(data)+'  '+n+'\n' for n,data in sorted(fs.items())).encode()
def include(f):
 rel=f.relative_to(w);n=str(rel)
 if n.startswith('候选/'):return 'objects' not in rel.parts and f.name!='log.json'
 if n.startswith('证据/'):return len(rel.parts)==2 and f.name in ('check.log','tests.log','csb.csv','new.json','history.log','history.tsv','incident.log','bench.log','bench1.tsv','bench2.tsv','bench3.tsv','ch33.log','all.log','bench.tsv','reasons.log','reasons.json','config.log','deploy.log','unmount.txt')
 if n.startswith('工具/'):return f.suffix in ('.py','.in','.c','.cpp','.sh') and f.name not in ('merge.py','guard.py','config.py','efi.py')
 return False
report=(w/'报告.md').read_text()
for ref in re.findall(r'\]\(([^)]+)\)',report):assert (w/ref).exists(),ref
files={str(f.relative_to(w)):f.read_bytes() for f in w.rglob('*') if f.is_file() and include(f) and f.name!='.DS_Store'}
files['报告.md']=re.sub(r'\[([^\]]+)\]\((?:\.\./|证据/identity.txt)[^)]*\)',r'\1（见本机归档）',report).encode()
files['SHA256SUMS.txt']=sums(files)
with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED) as z:
 for n,b in files.items():
  info=zipfile.ZipInfo.from_file(w/n,arcname=name+'/'+n) if n!='SHA256SUMS.txt' else zipfile.ZipInfo(name+'/'+n)
  z.writestr(info,b,compress_type=zipfile.ZIP_DEFLATED)
with tempfile.TemporaryDirectory() as t:
 sp.run(['/usr/bin/ditto','-x','-k',str(dest),t],check=True)
 p=Path(t)/name
 for n,b in files.items():assert (p/n).read_bytes()==b
 for ref in re.findall(r'\]\(([^)]+)\)',(p/'报告.md').read_text()):assert (p/ref).exists(),ref
 sp.run(['/usr/bin/codesign','--verify','--deep','--strict',next(p.glob('候选/*/candidate-build/*.kext'))],check=True)
 print('Archive extracted, all files, references and signature OK',len(files),dest.stat().st_size,digest(dest.read_bytes()))
(w/'SHA256SUMS.txt').write_bytes(sums({str(f.relative_to(w)):f.read_bytes() for f in w.rglob('*') if f.is_file() and f.name!='.DS_Store' and f!=w/'SHA256SUMS.txt'}))
