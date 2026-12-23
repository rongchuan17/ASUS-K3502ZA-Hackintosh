"""Build a one-field configuration control. Never writes the USB volume."""
from pathlib import Path
import copy
import difflib
import hashlib
import json
import plistlib
import re
import shutil
import subprocess
import struct
import zipfile
from macho_read import Image

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent
WORK = AUDIT.parent
case = json.loads((HERE/'case.json').read_text())
native = WORK/'asus-upgrade-20261029/backup/Library/Extensions'
gfx = Image(native/'AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics',
            'BA3AA1C0-FE6B-33B3-9D85-73F848394E3D')
fb = Image(native/'AppleIntelTGLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelTGLGraphicsFramebuffer',
           'B96A8448-9D17-3F78-B76D-15A0B359A9A0')
checks = []
def exact(image, at, raw, meaning):
    expected = bytes.fromhex(raw)
    assert image.read(at,len(expected)) == expected, hex(at)
    checks.append({'uuid':image.uuid,'va':hex(at),'bytes':raw,'meaning':meaning,'passed':True})
def literal(image, at, expected):
    data = image.read(at,7)
    assert data[:3] == bytes.fromhex('488d3d')
    target = at+7+struct.unpack_from('<i',data,3)[0]
    assert image.read(target,len(expected)) == expected
    checks.append({'uuid':image.uuid,'reference':hex(at),'literal_va':hex(target),
                   'literal':expected[:-1].decode(),'passed':True})

literal(gfx,0x23906,b'-noig\0')
exact(gfx,0x2390d,'ba04000000e80000000085c0743d','PE_parse_boot_argn then absent-argument branch to normal probe')
exact(gfx,0x23936,'4c89f7be01010000e8510300004531f64c89f04883c4285b415c415d415e415f5dc3',
      'Present argument records reason0x101 and returns nullptr before normal superclass probe')
checks.append(gfx.call(0x2393e,0x23c94))
exact(gfx,0x23958,'488b0549480a004c89f74c89fe4889daff90c8050000', 'Normal probe begins only at23958 and makes a superclass virtual call')
exact(gfx,0x23d8a,'488d3576200700488d95d0fbffff','Reason string published as IOResources/Triage')
literal(fb,0x60bb2,b'-DisableIOFB\0')
exact(fb,0x60bc2,'e80000000083f8010f85f4000000','Framebuffer probe uses independent disable flag')
assert b'-noig\0' not in fb.data

src = AUDIT/'fb-timing-divguard-v1/project/src/NootedGreen/kern_gen11.cpp'
source = src.read_text()
assert '-noig' not in source
assert '__ZN16IntelAccelerator5probeEP9IOServicePi' not in source
assert '{"__ZN16IntelAccelerator5startEP9IOService", start, this->ostart}' in source
a = source.index('unsigned long Gen11::start(void *that,void  *param_1)')
b = source.index('\nvoid Gen11::',a)
start = source[a:b]
assert start.index('xeRc6FwStart(that)') < start.index('FunctionCast(start, callback->ostart)')
assert start.index('thread_call_allocate(v71EmrEnforcer') > start.index('FunctionCast(start, callback->ostart)')
assert source.count('xeRc6FwStart(that)') == 1
native_verification = {'checks':checks,'native_noig_probe_path':True,
    'no_new_hook_required':True,'FB_has_no_noig_literal':True,
    'NG_source_has_no_noig_or_accelerator_probe_route':True,
    'NG_start_contains_FW_idle_and_EMR_worker_startups':True,
    'qualification_must_prove_probe_reason101_and_no_accelerator_services':True,
    'native_patch_replay_completed':False,
    'live_noig_branch_executed':False,
    'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),
    'graphics_uuid':gfx.uuid,'graphics_sha256':hashlib.sha256(gfx.data).hexdigest(),
    'framebuffer_uuid':fb.uuid,'framebuffer_sha256':hashlib.sha256(fb.data).hexdigest(),
    'limits':['Neither driver-load callbacks nor framebuffer execution are excluded.',
              'Absence of the accelerator must be verified after ordinary boot.',
              'A software framebuffer sleep blocker makes the control invalid.',
              'This is a differential control, not a repair or a single-worker isolation.'],
    'physical_EFI_writes':[],'power_actions':[]}
(HERE/'native-verification.json').write_text(json.dumps(native_verification,indent=2)+'\n')

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def files(p): return {str(f.relative_to(p)):sha(f) for f in sorted(p.rglob('*')) if f.is_file()}
backup = Path((AUDIT/'actual-gpu-power-route-20261102/latest-current-baseline.txt').read_text().strip())
base = json.loads((backup/'backup-manifest.json').read_text())
efi = Path('/Volumes/OC/EFI')
assert len(base)==305 and files(efi)==base
ng_path = 'OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'
assert sha(efi/ng_path)=='337031076c473095ec8ad4efd925a3bc43274423ef8023c3263c379ed858798c'
original = plistlib.loads((efi/'OC/config.plist').read_bytes())
cfg = copy.deepcopy(original)
guid = '7C436110-AB2A-4BBB-A880-FE41995C9F82'
args = cfg['NVRAM']['Add'][guid]['boot-args']
assert '-noig' not in args.split() and '-ngreenasusfullsleep' not in args.split()
assert '-ngreentglwithgfx' in args.split()
cfg['NVRAM']['Add'][guid]['boot-args']=args.rstrip()+' -noig'
unchanged=copy.deepcopy(cfg);unchanged['NVRAM']['Add'][guid]['boot-args']=args
assert unchanged==original and cfg['Kernel']==original['Kernel']
assert 'boot-args' in original['NVRAM']['Delete'][guid]
assert any(e.get('BundlePath')=='AsusK35FanControl.kext' and e.get('Enabled') for e in cfg['Kernel']['Add'])
packet=HERE/'review-package';packet.mkdir(exist_ok=False)
for profile in ['candidate','rollback']:
    p=packet/profile/'OC/config.plist';p.parent.mkdir(parents=True)
    p.write_bytes(plistlib.dumps(cfg,sort_keys=False) if profile=='candidate' else (efi/'OC/config.plist').read_bytes())
# The original binary is included as an independent rescue copy; not an installation target.
p=packet/'rescue-original'/ng_path;p.parent.mkdir(parents=True);shutil.copyfile(efi/ng_path,p)
validator=AUDIT/'capture-channel-audit/reference/oc-1.0.7/Utilities/ocvalidate/ocvalidate'
validation=[]
for profile in ['candidate','rollback']:
    p=packet/profile/'OC/config.plist';result=subprocess.run([str(validator),str(p)],capture_output=True,text=True)
    output=result.stdout+result.stderr;(HERE/('ocvalidate-'+profile+'.txt')).write_text(output)
    validation.append((result.returncode,re.sub(r'in \d+ (?:ms|milliseconds)','in TIME ms',output.replace(str(p),'CONFIG'))))
assert validation[0]==validation[1]
manifest={'case_uuid':case['case_uuid'],'partition_uuid':'44850DE5-5A93-43B2-AAC9-C455AF6047E4',
    'existing_files_to_replace':['OC/config.plist'],'new_NG_binary':False,
    'NG_uuid_unchanged':case['base_ng_uuid'],'NG_sha256_unchanged':sha(efi/ng_path),
    'added_boot_argument':'-noig','config_semantic_delta':['/NVRAM/Add/'+guid+'/boot-args'],
    'candidate_files':files(packet/'candidate'),'rollback_files':files(packet/'rollback'),
    'rescue_binary':{'relative_path':ng_path,'sha256':sha(efi/ng_path)},
    'baseline_EFI_files':305,'baseline_manifest':str(backup/'backup-manifest.json'),
    'fan_entries_preserved':True,'original_repair_binary_preserved':True,
    'original_FB_fake_DoZe_behavior_preserved':True,
    'validator_version':'1.0.7','validator_same_existing_issues':True,
    'validator_full_pass':validation[0][0]==0,'installed_OpenCore_matching_version_verified':False,
    'rescue_directory':'ASUS-NI1-'+case['case_uuid'].replace('-','')[:12],
    'installation_authorized':False,'sleep_authorized':False,'installed':False,
    'sleep_fixed':False,'physical_EFI_writes':[],'power_actions':[]}
(HERE/'candidate-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
(packet/'candidate-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
(HERE/'config.diff').write_text(''.join(difflib.unified_diff(
    plistlib.dumps(original,sort_keys=True).decode().splitlines(True),
    plistlib.dumps(cfg,sort_keys=True).decode().splitlines(True),fromfile='baseline/config.plist',tofile='noig/config.plist')))
print(json.dumps({'native_checks':len(checks),'existing_files_to_replace':1,'new_driver_binary':False,
                  'fan_and_NG_preserved':True,'validator_identical_existing_results':True,
                  'validator_full_pass':manifest['validator_full_pass'],'installed':False}))
