from pathlib import Path
import ast,hashlib,zipfile
r=Path('work/asus-sleep-case/linux-package/ASUS-Linux-Sleep');p=r/'asus-linux-sleep.py';old=p.read_text();s=old
pairs=[
('Offline Linux sleep evidence collector. Only explicit local test choice writes PM sysfs.','Linux 离线睡眠证据采集工具，只有在本机明确选择测试后才请求睡眠。'),
('Cannot identify backing filesystem','无法识别输出目录所在的文件系统'),
('Needs a writable disk/USB filesystem, not RAM/overlay/read-only media: ','请使用磁盘或 U 盘的可写分区，不能使用内存盘、overlay 或只读介质：'),
('At least 64 MiB free space is required','输出位置至少需要 64 MiB 可用空间'),
('Mounted disk/USB filesystems (the script does NOT mount or format anything):','当前已挂载的磁盘和 U 盘（脚本不会自动挂载或格式化）：'),
('Existing writable USB/data directory (Enter = script directory): ','请输入已挂载的可写数据目录（直接回车使用脚本所在目录）：'),
('Directory does not exist. Mount your data USB first.','目录不存在，请先挂载用于保存结果的数据分区。'),
('Rejected:','该位置不可用：'),
('Observed result: 1=normal wake; 2=no sleep/immediate return; 3=automatic restart;','请记录实际表现：1=正常唤醒；2=没有睡眠或立即返回；3=自动重启；'),
('4=forced power-off; 5=black screen/other; 6=uncertain','4=无响应后长按电源强制关机；5=黑屏或其他异常；6=不确定'),
('Result number: ','请输入结果编号：'),
('Optional notes (Enter to skip): ','补充说明（可用中文、拼音或英文，直接回车跳过）：'),
('UPLOAD THIS ZIP:','请上传这个 ZIP 文件：'),
('Unfinished test found:','发现上次未结束的测试：'),
('mode:','模式：'),
('Skipping: pm_test is not none; no changes made:','已跳过：pm_test 不是 none，本轮未修改设置：'),
('Mode not advertised; skipping:','内核未提供此模式，已跳过：'),
('TEST:','本轮测试：'),
('(Linux runtime selection only; original restored on return).','（仅临时选择 Linux 睡眠模式，返回后恢复原模式）'),
('Save any work. Keep AC power and peripherals unchanged. After the request,','请保存工作，保持电源和外设不变。请求睡眠后，'),
('do not touch input for 30 seconds, then SHORT-press power once to wake.','30 秒内不要碰键盘或触控板，之后短按一次电源键尝试唤醒。'),
('1=run this test; s=skip; q=finish and package. No test runs on Enter alone.','输入 1 开始本轮；输入 s 或直接回车跳过；输入 q 结束并打包。'),
('Choose: ','请选择：'),
('Cannot determine original mem_sleep selection','无法确认原来的 mem_sleep 模式，已停止测试'),
('Kernel did not select requested mode','内核未切换到所选模式，已停止测试'),
('Evidence saved:','睡眠前证据已保存：'),
('REQUESTING SLEEP NOW. Wait 30 seconds; SHORT-press power to wake.','现在请求睡眠。等待约 30 秒，再短按一次电源键尝试唤醒。'),
('WARNING: original mem_sleep selection was not restored; see restoration.json','注意：未恢复原来的 mem_sleep 模式，请查看 restoration.json。'),
('WARNING: could not restore original mode:','注意：恢复原来的睡眠模式失败：'),
('Existing writable directory on a mounted disk/USB','已经挂载的磁盘或 U 盘上的现有可写目录'),
('Linux only. Nothing changed.','本脚本只能在 Linux 下运行，尚未修改任何设置。'),
('Run as root (SystemRescue console already is root), or sudo python3 asus-linux-sleep.py','请以 root 身份运行。SystemRescue 默认控制台已是 root；其他系统可运行 sudo python3 asus-linux-sleep.py。'),
('Interactive terminal required; no unattended sleep test.','请在可交互的终端中运行；脚本不会无人确认就执行睡眠。'),
('ASUS K3502ZA Linux sleep collector v1','ASUS K3502ZA Linux 睡眠采集工具 v1（中文交互版）'),
('No EFI/ACPI patches, disk repair, driver install, persistent config, or RTC wake.','不修改 EFI 或 ACPI，不修复磁盘，不安装驱动，不写持久电源配置，不设置定时唤醒。'),
('0 = new case','0 = 新建采集记录'),
(' = continue ',' = 继续已有记录：'),
('Case number (Enter = 0): ','请选择记录编号（直接回车新建）：'),
('Selected case is not on persistent storage: ','所选记录不在可持久保存的存储位置：'),
('Case directory:','本次记录目录：'),
('Current mem_sleep:','当前 mem_sleep 模式：'),
('Already recorded mode','本记录已采集过模式'),
('in this case; not repeating.','，本次不重复测试。'),
('Stopping; packaging existing evidence.','已停止测试，正在打包已有证据。'),
('Collector stopped:','采集已停止：'),
('Finished. Copy the ZIP before leaving Linux. If a test rebooted the PC,','采集结束，请在退出 Linux 前复制生成的 ZIP。如果测试导致了重启，'),
('start this script again, use the SAME output directory and choose CONTINUE.','请重新运行脚本，使用同一输出目录，并选择继续原来的记录。')]
import tokenize,io
for a,b in pairs:assert a in old,a
tokens=[]
for token in tokenize.generate_tokens(io.StringIO(old).readline):
 if token.type==tokenize.STRING:
  value=ast.literal_eval(token.string)
  if isinstance(value,str):
   translated=value
   for a,b in sorted(pairs,key=lambda x:len(x[0]),reverse=True):translated=translated.replace(a,b)
   if translated!=value:token=token._replace(string=repr(translated))
 tokens.append(token)
s=tokenize.untokenize(tokens)
class MaskStrings(ast.NodeTransformer):
 def visit_Constant(self,node):
  if isinstance(node.value,(str,bytes)):return ast.copy_location(ast.Constant(value='TEXT'),node)
  return node
assert ast.dump(MaskStrings().visit(ast.parse(old)),include_attributes=False)==ast.dump(MaskStrings().visit(ast.parse(s)),include_attributes=False)
p.write_text(s)
p=r/'start.sh';p.write_text(p.read_text().replace('Python 3 is unavailable. No settings changed. Send a photo of this message.','未找到 Python 3，尚未修改任何设置。请拍下这条提示发回。'))
p=r/'使用说明.txt';p.write_text(p.read_text().replace('提示文字使用英文，避免 Linux 纯文本控制台缺少中文字体。','本版本使用中文交互提示。如果纯文本控制台显示方块，请运行 startx，进入图形桌面的终端后再运行脚本。').replace('首次 Case number 输入0或回车','首次在“请选择记录编号”处输入0或回车').replace('UPLOAD THIS ZIP:','“请上传这个 ZIP 文件：”'))
(r/'validation.txt').write_text('已验证 Python 与 Bash 语法。中文交互版仅更改显示文案；屏蔽字符串后的 Python AST 与上一版完全一致。上一版已通过模拟 sysfs 的模式选择/恢复、重启后续采、明确确认/退出及 pm_test 拒绝检查；未宣称完成真实 Linux 睡眠测试。\n')
(r/'SHA256SUMS.txt').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in sorted(r.iterdir()) if p.is_file() and p.name!='SHA256SUMS.txt'))
z=r.parent/'ASUS-Linux-Sleep-kit.zip'
with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED) as a:
 for p in sorted(r.iterdir()):
  if p.is_file():a.write(p,'ASUS-Linux-Sleep/'+p.name)
with zipfile.ZipFile(z) as a:assert a.testzip() is None;assert '中文交互版' in a.read('ASUS-Linux-Sleep/asus-linux-sleep.py').decode()
print('中文交互版已打包；显示文本以外的 Python AST 未变。')
