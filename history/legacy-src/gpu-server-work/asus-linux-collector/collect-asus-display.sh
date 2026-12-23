#!/usr/bin/env bash
# ASUS K3502ZA active-display baseline collector. No sleep/display mode tests.
set -u
if ! command -v python3 >/dev/null 2>&1; then
  echo '需要 python3。未采集、未修改设置。' >&2; exit 1
fi
exec python3 - "$@" <<'PY'
import os,sys,pathlib,subprocess,json,time,datetime,hashlib,tarfile,tempfile,platform,shutil

# Device reads are limited to explicit sysfs/debugfs files and read-only AUX.
# No register tools, PCI config writes, modesetting, modprobe, or power actions.
AUX_READER=r'''
import os,sys,json,time
fd=os.open(sys.argv[1],os.O_RDONLY)
out=sys.argv[2]; entries=[]
try:
 for base,size,label in [(0x100,32,'config-before'),(0,256,'0000'),(0x2200,256,'2200'),(0x200,256,'0200'),(0x300,256,'0300'),(0x400,32,'0400'),(0x600,16,'0600'),(0x700,256,'0700'),(0x100,32,'config-after')]:
  item={'address':hex(base),'requested':size,'label':label,'monotonic_ns':time.monotonic_ns()}
  data=bytearray()
  try:
   for offset in range(0,size,16):
    chunk=os.pread(fd,min(16,size-offset),base+offset)
    data.extend(chunk)
    if len(chunk)!=min(16,size-offset):raise OSError('short AUX read')
   item['ok']=True
  except OSError as e:item.update(ok=False,error=str(e))
  item['received']=len(data)
  with open(out+'/'+label+'.bin','wb') as f:f.write(data)
  entries.append(item)
  with open(out+'/reads.json','w') as f:json.dump(entries,f,indent=2)
finally:os.close(fd)
'''

def stamp():return {'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'monotonic_ns':time.monotonic_ns()}
def run(argv,timeout=12):
    try:
        r=subprocess.run(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=False)
        return r.returncode,r.stdout,r.stderr
    except subprocess.TimeoutExpired as e:return 124,e.stdout or b'',(e.stderr or b'')+b'\nTIMEOUT; partial output retained\n'
    except OSError as e:return 127,b'',str(e).encode()

def selftest():
    # Ordinary temporary file substitutes for AUX; never accesses real devices.
    with tempfile.TemporaryDirectory() as tmp:
        p=pathlib.Path(tmp);raw=bytes(i%256 for i in range(0x2300));(p/'aux').write_bytes(raw)
        (p/'out').mkdir();rc,_,err=run([sys.executable,'-c',AUX_READER,str(p/'aux'),str(p/'out')])
        assert rc==0,err
        records=json.loads((p/'out/reads.json').read_text());assert len(records)==9
        for r in records:
            assert r['ok']
            b=(p/'out'/ (r['label']+'.bin')).read_bytes();a=int(r['address'],16)
            assert b==raw[a:a+r['requested']]
        assert (p/'out/config-before.bin').read_bytes()==(p/'out/config-after.bin').read_bytes()
        rc,_,_=run([sys.executable,'-c','import time;time.sleep(1)'],timeout=.02);assert rc==124
    print('PASS: 9 bounded AUX range reads against temporary file; timeout handling. No hardware accessed.')

if sys.argv[1:]==['--self-test']:
    selftest();sys.exit(0)
if len(sys.argv)>2 or (len(sys.argv)==2 and sys.argv[1] in ('--help','-h')):
    print('用法：bash collect-asus-display.sh [输出目录]\n默认当前目录。请使用已挂载、可写的U盘目录。');sys.exit(0)
if platform.system()!='Linux':sys.exit('请在 ASUS 的 SystemRescue Linux 中运行；未执行采集。')
if os.geteuid()!=0:sys.exit('请以 root 运行（SystemRescue 终端通常已是 root）。')
for tool in ('cat','mount','umount'):
    if not shutil.which(tool):sys.exit('缺少工具：'+tool)
base=pathlib.Path(sys.argv[1] if len(sys.argv)==2 else os.getcwd()).expanduser().resolve()
if not base.is_dir():sys.exit('输出目录不存在，请先选一个已挂载的可写目录：'+str(base))
try:
    with tempfile.TemporaryFile(dir=base):pass
except OSError as e:sys.exit('输出目录不可写：'+str(e))
name='ASUS-K3502ZA-Linux-Display-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+os.urandom(3).hex()
root=base/name;root.mkdir(mode=0o700);events=[];mounted=False

def save(rel,data):
    f=root/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(data)
def capture(rel,argv,timeout=12):
    before=stamp();rc,out,err=run(argv,timeout);save(rel,out)
    if err:save(rel+'.stderr.txt',err)
    events.append(dict(file=rel,command=argv,returncode=rc,start=before,end=stamp()))
    return rc

def readfile(src,rel):return capture(rel,['cat',str(src)])

print('正在采集正常亮屏状态；不要合盖、切换分辨率或手动睡眠。',flush=True)
save('collection-start.json',json.dumps(stamp(),indent=2).encode())
save('README.txt',('Active display baseline only. No suspend/resume or display-off test.\n'
    'Reading display debugfs/AUX can temporarily acquire runtime power references.\n'
    'Power-domain snapshots before and after are not atomic with AUX or modeset state.\n'
    'Missing/error/timeout outputs are recorded in collection-events.json.\n'
    'No raw MMIO register dump, no driver rebind, no network/disk/user-file inventory.\n'
    'Kernel log may include machine identifiers. EDID may contain panel serials.\n').encode())
try:
    capture('system/kernel.txt',['uname','-r','-v','-m'])
    for src,rel in [('/etc/os-release','system/os-release.txt'),('/proc/cmdline','system/cmdline.txt'),('/proc/sys/kernel/random/boot_id','system/boot-id-before.txt'),('/proc/uptime','system/uptime-before.txt'),('/sys/power/mem_sleep','system/mem-sleep.txt')]:readfile(src,rel)
    for field in ('sys_vendor','product_name','product_version','board_vendor','board_name','bios_vendor','bios_version','bios_date'):
        readfile('/sys/class/dmi/id/'+field,'system/dmi/'+field+'.txt')
    capture('system/pci.txt',['lspci','-nnk'])
    capture('system/kernel-log-before.txt',['dmesg','--color=never'])
    for n in ('enable_psr','enable_fbc','enable_dc','enable_dpcd_backlight','modeset'):
        src=pathlib.Path('/sys/module/i915/parameters')/n
        if src.exists():readfile(src,'system/i915-parameters/'+n+'.txt')
    cards=[]
    for card in sorted(pathlib.Path('/sys/class/drm').glob('card[0-9]*')):
        if not card.name[4:].isdigit():continue
        driver=(card/'device/driver').resolve().name
        vendor=(card/'device/vendor')
        if not vendor.exists() or vendor.read_text().strip()!='0x8086':continue
        cards.append(card)
        save('drm/'+card.name+'/identity.json',json.dumps({'sysfs_device':str((card/'device').resolve()),'driver':driver},indent=2).encode())
        for field in ('vendor','device','revision','subsystem_vendor','subsystem_device','power/runtime_status','power/control'):
            readfile(card/'device'/field,'drm/'+card.name+'/'+field.replace('/','-')+'.txt')
        for conn in sorted(pathlib.Path('/sys/class/drm').glob(card.name+'-eDP-*')):
            for field in ('status','enabled','dpms','modes','edid'):
                readfile(conn/field,'drm/'+conn.name+'/'+field+('.bin' if field=='edid' else '.txt'))
    if not cards:events.append({'warning':'No Intel DRM card found. No driver changes attempted.'})
    dbg=pathlib.Path('/sys/kernel/debug')
    # Only virtual debugfs may be mounted. No storage partition is mounted.
    mounts=pathlib.Path('/proc/mounts').read_text()
    if not any(len(x.split())>2 and x.split()[1]=='/sys/kernel/debug' and x.split()[2]=='debugfs' for x in mounts.splitlines()):
        if dbg.is_dir():mounted=capture('system/debugfs-mount.txt',['mount','-t','debugfs','debugfs','/sys/kernel/debug'])==0
    selected=[]
    for card in cards:
        # card index is used only after verifying debugfs/name matches PCI BDF.
        bdf=(card/'device').resolve().name
        candidates=[]
        for entry in sorted((dbg/'dri').glob('*')):
            if not entry.is_dir() or not entry.name.isdigit():continue
            rc,out,_=run(['cat',str(entry/'name')])
            if rc==0 and bdf in out.decode(errors='replace'):candidates.append(entry)
        if not candidates:
            events.append({'warning':'No matching debugfs DRM root','card':card.name,'pci':bdf});continue
        for entry in candidates:
            dest='debugfs/'+entry.name
            selected.append((entry,dest))
            readfile(entry/'name',dest+'/name.txt')
            readfile(entry/'i915_power_domain_info',dest+'/power-domains-before.txt')
            for field in ('i915_display_info','i915_display_capabilities','i915_shared_dplls_info','i915_cdclk_info','i915_dmc_info','i915_psr_status','i915_fbc_status','i915_lpsp_status','state','i915_vbt','i915_opregion'):
                readfile(entry/field,dest+'/'+field+('.bin' if field in ('i915_vbt','i915_opregion') else '.txt'))
    auxroot=pathlib.Path('/sys/class/drm_dp_aux_dev')
    for aux in sorted(auxroot.glob('drm_dp_aux*')):
        rc,out,err=run(['cat',str(aux/'name')]);label=out.decode(errors='replace').strip()
        save('aux/'+aux.name+'/identity.json',json.dumps({'name':label,'sysfs_device':str(aux.resolve()),'name_read_rc':rc},indent=2).encode())
        # Internal route supplied by VBT: AUX A/DDI A/PHY A. Other AUX names
        # are inventoried only; never probe arbitrary external connectors.
        if rc or not ('AUX A' in label or 'eDP' in label):continue
        if not any((card/'device').resolve().name in str(aux.resolve()) for card in cards):
            events.append({'warning':'AUX device not matched to Intel PCI device; skipped','aux':aux.name});continue
        device=pathlib.Path('/dev')/aux.name
        if not device.exists():
            events.append({'warning':'AUX character device missing','device':str(device)});continue
        outdir=root/'aux'/aux.name/'dpcd';outdir.mkdir(parents=True,exist_ok=True)
        capture('aux/'+aux.name+'/read-output.txt',[sys.executable,'-c',AUX_READER,str(device),str(outdir)],timeout=25)
    for entry,dest in selected:readfile(entry/'i915_power_domain_info',dest+'/power-domains-after.txt')
    readfile('/proc/sys/kernel/random/boot_id','system/boot-id-after.txt')
    readfile('/proc/uptime','system/uptime-after.txt')
    capture('system/kernel-log-after.txt',['dmesg','--color=never'])
finally:
    if mounted:capture('system/debugfs-unmount.txt',['umount','/sys/kernel/debug'])
    save('collection-end.json',json.dumps(stamp(),indent=2).encode())
    save('collection-events.json',json.dumps(events,ensure_ascii=False,indent=2).encode())
    hashes=[]
    for f in sorted(root.rglob('*')):
        if f.is_file():hashes.append(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.relative_to(root).as_posix())
    save('SHA256SUMS.txt',('\n'.join(hashes)+'\n').encode())
    archive=base/(name+'.tar.gz')
    with tarfile.open(archive,'w:gz') as tar:tar.add(root,arcname=name)
    print('\n采集包：'+str(archive),flush=True)
    print('压缩包SHA256：'+hashlib.sha256(archive.read_bytes()).hexdigest(),flush=True)
    print('请在关机前把这个 .tar.gz 保存到可写U盘，再发给我。无需再测睡眠。',flush=True)
PY
