#!/usr/bin/env python3
'Linux 离线睡眠证据采集工具，只有在本机明确选择测试后才请求睡眠。'
import argparse,datetime,hashlib,json,os,pathlib,re,shutil,signal,subprocess,sys,time,zipfile
P=pathlib.Path
POWER=P('/sys/power')
ROOT=None

def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def stamp():return datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%SZ')
def read(p):
 try:return P(p).read_text(errors='replace').strip()
 except OSError as e:return 'UNAVAILABLE: '+str(e)
def boot():return read('/proc/sys/kernel/random/boot_id')
def save(p,obj):
 p=P(p);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('w') as f:json.dump(obj,f,indent=2,ensure_ascii=True);f.write('\n');f.flush();os.fsync(f.fileno())
def cmd(args,timeout=20):
 try:
  p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
  return p.returncode,p.stdout
 except FileNotFoundError:return 127,b'Command unavailable\n'
 except subprocess.TimeoutExpired as e:return 124,(e.stdout or b'')+b'\nTIMED OUT\n'
def modes():
 s=read(POWER/'mem_sleep');m=re.search(r'\[([^]]+)\]',s)
 return s.replace('[','').replace(']','').split(),m[1] if m else None

def mounts():
 items=[]
 def unescape(s):return re.sub(r'\\([0-7]{3})',lambda m:chr(int(m[1],8)),s)
 for l in P('/proc/self/mountinfo').read_text().splitlines():
  a,b=l.split(' - ',1);a=a.split();b=b.split()
  items.append(dict(target=unescape(a[4]),fstype=b[0],source=unescape(b[1]),options=a[5].split(',')))
 return items

def persistent(path):
 path=path.resolve();matches=[m for m in mounts() if path==P(m['target']) or P(m['target']) in path.parents]
 if not matches:return False,'无法识别输出目录所在的文件系统'
 m=max(matches,key=lambda m:len(m['target']))
 allowed={'vfat','exfat','ext2','ext3','ext4','btrfs','xfs','ntfs','ntfs3','fuseblk','f2fs'}
 if m['fstype'] not in allowed or not m['source'].startswith('/dev/') or 'rw' not in m['options']:
  return False,'请使用磁盘或 U 盘的可写分区，不能使用内存盘、overlay 或只读介质：'+str(m)
 if shutil.disk_usage(path).free<64*1024*1024:return False,'输出位置至少需要 64 MiB 可用空间'
 try:
  probe=path/('.asus-write-check-'+str(os.getpid()))
  with probe.open('x') as f:f.write('persistent output check\n');f.flush();os.fsync(f.fileno())
  probe.unlink()
 except OSError as e:return False,str(e)
 return True,m

def choose_base(arg):
 print('\n当前已挂载的磁盘和 U 盘（脚本不会自动挂载或格式化）：')
 for m in mounts():
  if m['source'].startswith('/dev/') and m['fstype'] not in ['squashfs','iso9660']:
   print(' ',m['target'],' <= ',m['source'],m['fstype'],','.join(m['options']))
 suggested=P(__file__).resolve().parent
 while True:
  value=arg or input('请输入已挂载的可写数据目录（直接回车使用脚本所在目录）：').strip()
  path=P(value).expanduser() if value else suggested
  if not path.is_dir():print('目录不存在，请先挂载用于保存结果的数据分区。');arg=None;continue
  ok,detail=persistent(path)
  if ok:return path.resolve(),detail
  print('该位置不可用：',detail);arg=None

def snapshot(out):
 out.mkdir(parents=True,exist_ok=False)
 save(out/'identity.json',dict(utc=utc(),boot_id=boot(),uptime=read('/proc/uptime'),mem_sleep=read(POWER/'mem_sleep'),kernel=read('/proc/sys/kernel/osrelease')))
 commands={'dmesg':['dmesg','--color=never'],'kernel-journal':['journalctl','-k','-b','--no-pager','-o','short-monotonic'],'pci':['lspci','-nnk'],'usb-tree':['lsusb','-t'],'usb':['lsusb'],'disks':['lsblk','-o','NAME,SIZE,FSTYPE,LABEL,MOUNTPOINTS'],'inhibitors':['systemd-inhibit','--list','--no-pager'],'wakeup-sources':['cat','/sys/kernel/debug/wakeup_sources']}
 results={}
 for name,args in commands.items():
  rc,data=cmd(args);(out/(name+'.txt')).write_bytes(data);results[name]=rc
 lines=(out/'dmesg.txt').read_text(errors='replace').splitlines()
 (out/'sleep-focused.txt').write_text('\n'.join(l for l in lines if re.search(r'PM:|ACPI: PM|suspend|resume|i915|xe |watchdog|timeout|failed',l,re.I))+'\n')
 paths=['/proc/cmdline','/proc/acpi/wakeup','/sys/class/dmi/id/sys_vendor','/sys/class/dmi/id/product_name','/sys/class/dmi/id/bios_version','/sys/class/dmi/id/bios_date']
 paths += [str(POWER/n) for n in ['state','mem_sleep','disk','pm_async','pm_test','pm_wakeup_irq']]
 paths += [str(p) for p in (POWER/'suspend_stats').glob('*') if p.is_file()]
 paths += ['/sys/kernel/debug/suspend_stats','/sys/kernel/debug/pmc_core/slp_s0_residency_usec','/sys/kernel/debug/pmc_core/substate_residencies']
 for card in P('/sys/class/drm').glob('card[0-9]*'):
  if '-' not in card.name:
   paths += [str(card/'device/power'/n) for n in ['runtime_status','runtime_active_time','runtime_suspended_time']]
 for path in paths:
  rc,data=cmd(['cat',path],timeout=5);name=path.strip('/').replace('/','__');(out/(name+'.txt')).write_bytes(data);results[path]=rc
 save(out/'command-status.json',results)
 os.sync()

def acpi(out):
 out.mkdir(exist_ok=True);manifest=[]
 for table in sorted(P('/sys/firmware/acpi/tables').glob('*')):
  # Allowlist excludes MSDM / Windows product key and unrelated private tables.
  if table.name not in ['DSDT','FACP','LPIT','ECDT','APIC','HPET','MCFG'] and not table.name.startswith('SSDT'):continue
  if not table.is_file():continue
  try:
   data=table.read_bytes();(out/(table.name+'.aml')).write_bytes(data)
   manifest.append(dict(name=table.name,size=len(data),sha256=hashlib.sha256(data).hexdigest(),checksum_mod256=sum(data)%256))
  except OSError as e:manifest.append(dict(name=table.name,error=str(e)))
 save(out/'manifest.json',manifest)

def observe():
 choices={'1':'normal_screen_and_input_after_wake','2':'no_visible_sleep_or_immediate_return','3':'automatic_restart','4':'forced_poweroff_after_unresponsive','5':'black_screen_or_other_problem','6':'uncertain'}
 print('\n请记录实际表现：1=正常唤醒；2=没有睡眠或立即返回；3=自动重启；')
 print('4=无响应后长按电源强制关机；5=黑屏或其他异常；6=不确定')
 while True:
  value=input('请输入结果编号：').strip()
  if value in choices:break
 return dict(user_result=choices[value],notes=input('补充说明（可用中文、拼音或英文，直接回车跳过）：').strip(),utc=utc())

def pack(root):
 output=root.with_suffix('.zip');temp=output.with_name(output.name+'.tmp')
 with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
  for f in sorted(root.rglob('*')):
   if f.is_file() and not f.is_symlink():z.write(f,str(P(root.name)/f.relative_to(root)))
 os.replace(temp,output);os.sync()
 print('\n请上传这个 ZIP 文件：',output,flush=True)
 return output

def heartbeat(out):
 # Read-only userspace liveness evidence; no power assertions or scheduled wake.
 deadline=time.time()+240
 with (out/'heartbeat.jsonl').open('a',buffering=1) as f:
  while time.time()<deadline and not (out/'heartbeat-stop').exists():
   f.write(json.dumps(dict(utc=utc(),boot_id=boot(),uptime=read('/proc/uptime')))+'\n');f.flush();os.fsync(f.fileno());time.sleep(1)

def recover(root):
 for t in sorted(root.glob('test-*')):
  state=t/'state.json'
  if not state.exists():continue
  info=json.loads(state.read_text())
  if info.get('phase')!='requesting':continue
  print('\n发现上次未结束的测试：',t.name,'模式：',info['mode'])
  snapshot(t/('recovery-'+stamp()))
  save(t/'recovery-result.json',dict(before_boot=info['boot_id'],after_boot=boot(),same_boot=info['boot_id']==boot(),observation=observe(),note='Boot change proves restart, not its cause.'))
  info['phase']='recovered-after-interruption';save(state,info)


def test(root,mode):
 available,original=modes()
 pm_test=read(POWER/'pm_test')
 if not pm_test.startswith('UNAVAILABLE:') and '[none]' not in pm_test:
  print('已跳过：pm_test 不是 none，本轮未修改设置：',pm_test);return
 if mode not in available:print('内核未提供此模式，已跳过：',mode);return
 print('\n本轮测试：',mode,'（仅临时选择 Linux 睡眠模式，返回后恢复原模式）')
 print('请保存工作，保持电源和外设不变。请求睡眠后，')
 print('30 秒内不要碰键盘或触控板，之后短按一次电源键尝试唤醒。')
 print('输入 1 开始本轮；输入 s 或直接回车跳过；输入 q 结束并打包。')
 choice=input('请选择：').strip().lower()
 if choice=='q':raise StopIteration
 if choice!='1':return
 folder=root/('test-'+mode+'-'+stamp());folder.mkdir()
 snapshot(folder/'before')
 meta=dict(mode=mode,original_mode=original,boot_id=boot(),utc=utc(),phase='baseline-saved')
 save(folder/'state.json',meta)
 process=None;changed=False
 try:
  if original is None:raise RuntimeError('无法确认原来的 mem_sleep 模式，已停止测试')
  (POWER/'mem_sleep').write_text(mode+'\n');changed=True
  if modes()[1]!=mode:raise RuntimeError('内核未切换到所选模式，已停止测试')
  save(folder/'selected.json',dict(utc=utc(),mem_sleep=read(POWER/'mem_sleep')))
  process=subprocess.Popen([sys.executable,str(P(__file__).resolve()),'--heartbeat',str(folder)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
  meta.update(phase='requesting',request_utc=utc(),uptime_before=read('/proc/uptime'));save(folder/'state.json',meta);os.sync()
  print('睡眠前证据已保存：',folder,flush=True);print('现在请求睡眠。等待约 30 秒，再短按一次电源键尝试唤醒。',flush=True)
  try:
   (POWER/'state').write_text('mem\n')
   save(folder/'command-return.json',dict(utc=utc(),boot_id=boot(),uptime=read('/proc/uptime'),note='A returned sysfs write alone does not prove a completed sleep/wake cycle.'))
  except OSError as e:save(folder/'command-error.json',dict(utc=utc(),error=str(e)))
  snapshot(folder/'after')
  save(folder/'observation.json',observe())
  meta['phase']='returned-and-observed';save(folder/'state.json',meta)
 finally:
  (folder/'heartbeat-stop').write_text('stop\n')
  if process:
   try:process.wait(timeout=3)
   except subprocess.TimeoutExpired:process.terminate()
  if changed and original and boot()==meta['boot_id']:
   try:
    (POWER/'mem_sleep').write_text(original+'\n')
    save(folder/'restoration.json',dict(utc=utc(),expected=original,actual=modes()[1],success=modes()[1]==original))
    if modes()[1]!=original:print('注意：未恢复原来的 mem_sleep 模式，请查看 restoration.json。')
   except OSError as e:
    save(folder/'restoration.json',dict(error=str(e),success=False));print('注意：恢复原来的睡眠模式失败：',e)
  os.sync()
 pack(root)


def main():
 global ROOT
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',help='已经挂载的磁盘或 U 盘上的现有可写目录');parser.add_argument('--heartbeat',type=P,help=argparse.SUPPRESS);a=parser.parse_args()
 if a.heartbeat:heartbeat(a.heartbeat);return
 if sys.platform!='linux':raise SystemExit('本脚本只能在 Linux 下运行，尚未修改任何设置。')
 if os.geteuid()!=0:raise SystemExit('请以 root 身份运行。SystemRescue 默认控制台已是 root；其他系统可运行 sudo python3 asus-linux-sleep.py。')
 if not sys.stdin.isatty():raise SystemExit('请在可交互的终端中运行；脚本不会无人确认就执行睡眠。')
 print('ASUS K3502ZA Linux 睡眠采集工具 v1（中文交互版）\n不修改 EFI 或 ACPI，不修复磁盘，不安装驱动，不写持久电源配置，不设置定时唤醒。')
 base,fs=choose_base(a.output)
 cases=sorted([p for p in base.glob('ASUS-LinuxSleep-*') if p.is_dir() and (p/'case.json').exists()],reverse=True)
 print('\n0 = 新建采集记录')
 for i,p in enumerate(cases[:8],1):print(str(i)+' = 继续已有记录：'+p.name)
 while True:
  selection=input('请选择记录编号（直接回车新建）：').strip() or '0'
  if selection.isdigit() and 0<=int(selection)<=min(len(cases),8):break
 if int(selection):ROOT=cases[int(selection)-1]
 else:
  ROOT=base/('ASUS-LinuxSleep-'+stamp());ROOT.mkdir()
  save(ROOT/'case.json',dict(version=1,created_utc=utc(),boot_id=boot(),initial_mem_sleep=read(POWER/'mem_sleep'),output_filesystem=fs,notes='Sleep and wake remain unverified until actual kernel events and user observations are reviewed.'))
 valid,detail=persistent(ROOT)
 if not valid:raise SystemExit('所选记录不在可持久保存的存储位置：'+str(detail))
 print('\n本次记录目录：',ROOT)
 try:
  recover(ROOT)
  snapshot(ROOT/('baseline-'+stamp()));acpi(ROOT/'acpi');pack(ROOT)
  print('\n当前 mem_sleep 模式：',read(POWER/'mem_sleep'))
  for mode in ['s2idle','deep']:
   if any(p.name.startswith('test-'+mode+'-') and (p/'state.json').exists() and json.loads((p/'state.json').read_text()).get('phase') in ['returned-and-observed','recovered-after-interruption'] for p in ROOT.glob('test-*')):
    print('本记录已采集过模式',mode,'，本次不重复测试。');continue
   test(ROOT,mode)
 except (KeyboardInterrupt,EOFError,StopIteration):print('\n已停止测试，正在打包已有证据。')
 except Exception as e:save(ROOT/('collector-error-'+stamp()+'.json'),dict(error=repr(e),utc=utc()));print('采集已停止：',e)
 finally:pack(ROOT)
 print('采集结束，请在退出 Linux 前复制生成的 ZIP。如果测试导致了重启，')
 print('请重新运行脚本，使用同一输出目录，并选择继续原来的记录。')
if __name__=='__main__':main()
