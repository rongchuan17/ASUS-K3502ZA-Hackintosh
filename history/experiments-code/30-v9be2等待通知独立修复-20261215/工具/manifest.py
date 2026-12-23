from context import *
import hashlib
report=root/'显卡驱动等待通知修复对照.md'
doc=report.read_text()
links=re.findall(r'\]\(([^)]+)\)',doc)
for link in links:
 check((root/link).is_file(),link)
print('verified links',len(links))
dest=root/'SHA256SUMS.txt'
p=[x for x in sorted(root.rglob('*')) if x.is_file() and x!=dest]
dest.write_text(''.join(sha(x)+'  '+str(x.relative_to(root))+'\n' for x in p))
verified=0
for row in dest.read_text().splitlines():
 value,name=row.split('  ',1)
 check(value==sha(root/name),'hash '+name)
 verified+=1
print('verified files',verified)
