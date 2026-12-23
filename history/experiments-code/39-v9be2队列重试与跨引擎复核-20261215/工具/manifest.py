from pathlib import Path
import hashlib,re
root=Path(__file__).resolve().parents[1]
doc=next(root.glob('*.md'))
links=re.findall(r'\]\(([^)]+)\)',doc.read_text())
for x in links:
 if not (root/x).is_file():raise ValueError(x)
dest=root/'SHA256SUMS.txt'
files=[p for p in sorted(root.rglob('*')) if p.is_file() and p!=dest]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
dest.write_text(''.join(sha(p)+'  '+str(p.relative_to(root))+'\n' for p in files))
for line in dest.read_text().splitlines():
 h,name=line.split('  ',1)
 if sha(root/name)!=h:raise ValueError(name)
print('verified links',len(links),'files',len(files))
