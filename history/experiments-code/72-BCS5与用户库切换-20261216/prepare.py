from pathlib import Path
import hashlib,subprocess as sp,shutil,json
root=Path('..')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def tree(p):return {str(x.relative_to(p)):sha(x) for x in p.rglob('*') if x.is_file()}
backup=Path('回退')
for line in next(root.glob('56-*/证据/installed.sha')).read_text().splitlines():
 h,path=line.split(None,1);p=Path(path);assert sha(p)==h
 if 'xedrv' in path:
  b=p.parents[2];dest=backup/b.name
  for f in b.rglob('*'):
   assert not f.is_symlink()
   x=dest/f.relative_to(b)
   if f.is_dir():x.mkdir(exist_ok=True,parents=True)
   else:
    x.parent.mkdir(exist_ok=True,parents=True)
    if not x.exists():shutil.copyfile(f,x)
    x.chmod(f.stat().st_mode&0o777)
  assert tree(dest)==tree(b)
  (backup/'bundle.json').write_text(json.dumps(tree(b),sort_keys=True,indent=1))
 else:
  shutil.copyfile(p,backup/p.name);assert sha(backup/p.name)==h
for pat in ['56-*/回滚/config.plist','56-*/回滚/rcs1.plist']:
 p=next(root.glob(pat));shutil.copyfile(p,backup/p.name)
for pat in ['65-*/候选/bcs/candidate-build/*.kext','67-*/候选/*.dylib','68-*/候选/*.dylib']:
 p=next(root.glob(pat));sp.run(['codesign','--verify','--strict','--deep',p],check=True)
 print(p,sha(p) if p.is_file() else tree(p))
print(len(tree(b)),sha(backup/'bundle.json'))
