"""Read-only offline review of this branch. Does not install, load, or power-manage."""
from pathlib import Path
import hashlib,json,re,struct,subprocess,difflib
ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent/'fb-timing-divguard-v1'
SRC=ROOT/'project/src/NootedGreen';OLD=BASE/'project/src/NootedGreen';CHECK=ROOT/'checks'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
new_files={'ASUSStopPoweroffPlan.hpp','ASUSStopPoweroffRuntime.hpp'}
old_files={p.relative_to(OLD).as_posix() for p in OLD.rglob('*') if p.is_file()}
new_names={p.relative_to(SRC).as_posix() for p in SRC.rglob('*') if p.is_file()}
assert new_names-old_files==new_files and not old_files-new_names
modified=[p for p in sorted(old_files) if sha(SRC/p)!=sha(OLD/p)]
assert modified==['kern_gen11.cpp']
before=(OLD/'kern_gen11.cpp').read_text();after=(SRC/'kern_gen11.cpp').read_text()
inverses=[
 ('#include "ASUSStopPoweroffRuntime.hpp"\n',''),
 ('\t\tASUSStopPoweroffRuntime::prepare(address,size);\n',''),
 ('\t\tASUSStopPoweroffRuntime::enableAfterRoutes();\n',''),
 ('// stopGraphicsEngine is shared by native power-off, service stop, and other callers.\n// Stop-specific: ring snapshot, V155 save/restore, V162 PERCTX clear,',
  '// stopGraphicsEngine is the real GPU reset entry point on this binary (resetGraphicsEngine\n// symbol is absent). Stop-specific: ring snapshot, V155 save/restore, V162 PERCTX clear,'),
 ('__attribute__((noinline)) unsigned long Gen11::stopGraphicsEngine(void *that)','unsigned long Gen11::stopGraphicsEngine(void *that)'),
 ('\tconst bool nativePoweroff = ASUSStopPoweroffRuntime::enter(\n\t\treinterpret_cast<uintptr_t>(__builtin_return_address(0)));\n',''),
 ('\tASUSStopPoweroffRuntime::returned(nativePoweroff);\n',''),
 ('\t\t// V155 remains intact for other callers. A validated native state-0 stop\n\t\t// must not re-enable RCS after the original has disabled the accelerator.\n\t\tif (ASUSStopPoweroff::restoreRcs(v155SavedRcsCtl,nativePoweroff))\n\t\t\tNGreen::callback->writeReg32(RING_CTL(RENDER_RING_BASE), v155SavedRcsCtl | 1);\n\t\telse if (v155SavedRcsCtl != 0 && nativePoweroff)\n\t\t\tASUSStopPoweroffRuntime::skippedRestore();',
  '\t\t// V155: restore RCS ring enable so Apple\'s startGraphicsEngine can take over\n\t\tif (v155SavedRcsCtl != 0)\n\t\t\tNGreen::callback->writeReg32(RING_CTL(RENDER_RING_BASE), v155SavedRcsCtl | 1);'),
]
undone=after
for new,old in inverses:
    assert undone.count(new)==1,new
    undone=undone.replace(new,old)
assert undone==before,'Unreviewed changes outside the exact edit list'
(CHECK/'source.diff').write_text(''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='fb-timing-divguard-v1/kern_gen11.cpp',tofile='stop-poweroff-guard-v1/kern_gen11.cpp')))
base_bin=BASE/'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
candidate=ROOT/'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
assert sha(base_bin)=='337031076c473095ec8ad4efd925a3bc43274423ef8023c3263c379ed858798c'
build=json.loads((ROOT/'candidate-build/result.json').read_text());assert sha(candidate)==build['sha256']
imports=lambda p:set(subprocess.check_output(['/usr/bin/nm','-u',str(p)],text=True).splitlines())
assert imports(candidate)==imports(base_bin),'Unexpected import change'
symbols=subprocess.check_output(['/usr/bin/nm','-n',str(candidate)],text=True)
(CHECK/'candidate-symbols.txt').write_text(symbols)
oid=int(re.search(r'^([0-9a-f]+) \S _sysctl__debug_ngreen_asus_stop_poweroff$',symbols,re.M)[1],16)
binary=candidate.read_bytes();segments=[];off=32
for _ in range(struct.unpack_from('<I',binary,16)[0]):
    cmd,n=struct.unpack_from('<II',binary,off)
    if cmd==0x19:segments.append(struct.unpack_from('<QQQQ',binary,off+24))
    off+=n
def fileoff(va):
    for vm,vs,fo,fs in segments:
        if vm<=va<vm+fs:return fo+va-vm
    raise AssertionError('Unmapped symbol')
kind=struct.unpack_from('<I',binary,fileoff(oid)+20)[0]
assert kind==0x80c00005 and kind&0x80000000 and not kind&0x40000000
asm=subprocess.check_output(['/usr/bin/otool','-tvV',str(candidate)],text=True)
(CHECK/'candidate-full.asm').write_text(asm)
picked=[];capture=False
for line in asm.splitlines():
    if line and not line[0].isspace() and line.endswith(':'):
        capture=('stopGraphicsEngine' in line and 'Gen11' in line) or ('ASUSStopPoweroffRuntime' in line and 'handler' in line)
    if capture:picked.append(line)
selected='\n'.join(picked)+'\n';(CHECK/'candidate-selected.asm').write_text(selected)
assert '0x8(%rbp)' in selected and 'enabledReturn' in selected and 'skippedRestores' in selected
for name in new_files:
    text=(SRC/name).read_text()
    assert all(term not in text for term in ['writeReg32','readReg32','IOLockLock','IOSleep','IODelay','routeFunction','thread_call_allocate'])
for preserved in ['ASUSFbtDividePlan.hpp','ASUSFbtDivideInstall.hpp','ASUSUiTimeoutInstall.hpp','ASUSBcsBatchTrace.hpp']:
    assert sha(SRC/preserved)==sha(OLD/preserved)
host_log=json.loads((CHECK/'policy-test-result.json').read_text())
assert len(host_log)==3 and all(x['returncode']==0 and not x['stderr'] for x in host_log)
executions=[json.loads(x['stdout']) for x in host_log[1:]]
assert all(x['pass'] for x in executions)
signed=subprocess.run(['/usr/bin/codesign','--verify','--strict',str(ROOT/'candidate-build/NootedGreen.kext')],capture_output=True,text=True)
assert signed.returncode==0,signed.stderr
result={'pass':True,'case_uuid':json.loads((ROOT/'case.json').read_text())['case_uuid'],
    'module_uuid':build['module_uuid'],'sha256':sha(candidate),'modified_existing_source_files':modified,
    'new_source_headers':sorted(new_files),'exact_source_inverse_passed':True,'new_imports':[],
    'readonly_oid_kind':hex(kind),'compiled_caller_from_frame0_confirmed':True,
    'strict_signature_passed':True,'host_sanitizers':'ASan+UBSan',
    'fixture_kinds':['exact standalone TGL','actual AuxiliaryKernelExtensions.kc detached text'],
    'corruptions_rejected':sum(x['corruptions_rejected'] for x in executions),
    'policy_samples':sum(x['policy_samples'] for x in executions),
    'call_entry_jump_executions':sum(x['native_call_entry_jump_executions'] for x in executions),
    'native_text_writes_added':False,'new_native_hooks':False,'new_waits_or_MMIO':False,
    'hardware_qualified':False,'actual_failed_sleep_route_observed':False,
    'rapid_keyboard_return_regression_qualified':False,'installed':False,
    'new_installation_authorized':False,'sleep_authorized':False,'physical_writes':[],'power_actions':[]}
(CHECK/'verification.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
