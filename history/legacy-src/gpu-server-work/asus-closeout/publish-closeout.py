from pathlib import Path
import hashlib,json,shutil
src=Path('/Users/a123456/Documents/ChatGPT/服务器/work/asus-closeout/deliverables')
dst=Path('/Users/a123456/Documents/Codex/2026-10-26/files-pasted-by-the-user-asus/outputs/ASUS-Cursor-v10')
assert (dst/'installation-status.json').is_file()
assert not (dst/'archive').exists(), 'Archive already exists; inspect before replacing'
shutil.copytree(src/'archive',dst/'archive',copy_function=shutil.copyfile,symlinks=True)
for name in ['修复结案记录.md','final-status.json']:
 shutil.copyfile(src/name,dst/name)
status=json.loads((dst/'final-status.json').read_text())
(dst/'installation-status.json').write_text(json.dumps(status,indent=2)+'\n')
p=dst/'README.md';text=p.read_text()
text=text.replace('这是第一个针对v9新证据的修复实验，尚未实机验证。','本机实机验证通过：小指针正常，SDR拖窗不掉帧。最终报告为20261027-013709，修复已执行，8份样本当前槽共94208像素与模型零差异。详见同目录修复结案记录.md。')
text=text.replace('实际fence寄存器留待v10读取验证，不能提前声称已读到某个具体寄存器值。','最终v10报告已确认实际fence 0：lo=0x1、hi=0x3fff05b，范围[0,0x4000000)，X tiling，pitch=11776，覆盖两个光标槽。')
p.write_text(text)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
for source in src.rglob('*'):
 if source.is_file():
  target=dst/source.relative_to(src)
  assert target.is_file() and sha(source)==sha(target),str(target)
(dst/'SHA256SUMS.txt').write_text(''.join(sha(p)+'  '+str(p.relative_to(dst))+'\n' for p in sorted(dst.rglob('*')) if p.is_file() and p.name!='SHA256SUMS.txt' and not {'backups','results','archive'}.intersection(p.relative_to(dst).parts)))
print('Published verified EFI archive, source/build bundle, closeout record and final status. Active EFI was not modified.')
