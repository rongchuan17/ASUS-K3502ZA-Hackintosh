import subprocess as sp,plistlib,json,hashlib
from pathlib import Path
o=Path(__file__).resolve().parents[1];a=next((o.parent/'07-增量诊断').glob('20261214-v9bb-审计*'))
uuid='9C84351A-3C37-40DE-897C-8AA97861A58B'
def probe():return plistlib.loads(sp.check_output(['/usr/sbin/diskutil','info','-plist',uuid]))
d=probe()
if not (d['DiskUUID'].upper()==uuid and d['Content']=='EFI' and d['Internal'] and d['DeviceIdentifier']=='disk0s10' and not d.get('MountPoint')):raise SystemExit('Unexpected partition')
cmd="""set -eu
uuid=9C84351A-3C37-40DE-897C-8AA97861A58B
mp=$(/usr/bin/mktemp -d /private/tmp/v9bb-read.XXXXXXXX)
trap '/bin/rmdir "$mp"' EXIT
/usr/sbin/diskutil mount readOnly nobrowse -mountPoint "$mp" "$uuid" >/dev/null
trap 'cd /; /usr/sbin/diskutil unmount "$uuid" >/dev/null && /bin/rmdir "$mp"' EXIT
test "$(/usr/sbin/diskutil info -plist "$uuid" | /usr/bin/plutil -extract MountPoint raw -o - -)" = "$mp"
cd "$mp/EFI/OC"
/usr/bin/shasum -a 256 config.plist Kexts/NootedGreenK3502ZAV9bbFullFix.kext/Contents/MacOS/NootedGreen Kexts/NootedGreenK3502ZAV9bbFullFix.kext/Contents/Info.plist
/usr/bin/plutil -extract Kernel.Add xml1 -o - config.plist
cd /
"""
script='on run argv\nreturn do shell script (item 1 of argv) with administrator privileges with prompt "只读核对 v9bb 的 EFI 配置和 NootedGreen 内核，完成后卸载"\nend run'
try:
 p=sp.run(['/usr/bin/osascript','-e',script,cmd],stdout=sp.PIPE,stderr=sp.PIPE,text=True)
 if p.returncode:raise SystemExit(p.stderr[:400])
 c,k,i,xml=p.stdout.split('\n',3)
 rows=plistlib.loads(xml.encode());active=[x['BundlePath'] for x in rows if x.get('Enabled') and x['BundlePath'].startswith('NootedGreen')]
 rec=json.loads(next(a.glob('deploy/apply-live*json')).read_text())
 print('disk0s10',uuid,'enabled',active)
 print(c,k,i,sep='\n')
 print('config_matches_receipt',c.split()[0]==rec['after_config_sha256'],'kext_matches_receipt',k.split()[0]==rec['active_kext_sha256'],'plist_matches_candidate',i.split()[0]==hashlib.sha256((a/'kernel-v9bb/candidate-build'/rec['active_kext']/'Contents/Info.plist').read_bytes()).hexdigest())
finally:print('unmounted',not probe().get('MountPoint'))
