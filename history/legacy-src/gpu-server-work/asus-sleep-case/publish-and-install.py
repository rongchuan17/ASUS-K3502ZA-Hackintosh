from pathlib import Path
import hashlib,shutil,subprocess,sys
source=Path('/Users/a123456/Documents/ChatGPT/服务器/work/asus-sleep-case/package')
target=Path('/Users/a123456/Documents/Codex/2026-10-26/files-pasted-by-the-user-asus/outputs/ASUS-Sleep-Diagnosis')
assert not target.exists(),'Sleep case already exists; inspect before overwriting'
shutil.copytree(source,target,copy_function=shutil.copyfile,symlinks=True)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
for p in source.rglob('*'):
 if p.is_file():assert sha(p)==sha(target/p.relative_to(source)),str(p)
subprocess.run([sys.executable,str(target/'install-status-kext.py')],check=True)
