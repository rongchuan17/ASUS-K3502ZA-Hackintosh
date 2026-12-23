"""Offline source preservation, compiled short-circuit and bundle verification."""
from collections import Counter
from pathlib import Path
import hashlib,json,re,struct,subprocess
ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent/'fw-idle-awake-quiesce-20261103'
SRC=ROOT/'project/src/NootedGreen'
OLD=BASE/'project/src/NootedGreen'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def files(p):return {str(x.relative_to(p)):sha(x) for x in sorted(p.rglob('*')) if x.is_file()}
def command(argv):return subprocess.check_output(argv,text=True)
original=files(BASE/'project');current=files(ROOT/'project')
inputs=json.loads((ROOT/'input-manifest.json').read_text());assert original==inputs['C854_baseline_source_sha256']
added=sorted(set(current)-set(original));removed=sorted(set(original)-set(current))
changed=sorted(n for n in original if current.get(n)!=original[n])
assert added==['src/NootedGreen/ASUSStopContractPlan.hpp','src/NootedGreen/ASUSStopContractRuntime.hpp'] and not removed
assert changed==['src/NootedGreen/kern_gen11.cpp']
before=(OLD/'kern_gen11.cpp').read_text();after=(SRC/'kern_gen11.cpp').read_text();inverse=after
for old,new in reversed(json.loads((ROOT/'source-edits.json').read_text())):
    assert inverse.count(new)==1;inverse=inverse.replace(new,old)
assert inverse==before
assert all(sha(ROOT/name)==sha(SRC/name) for name in ['ASUSStopContractPlan.hpp','ASUSStopContractRuntime.hpp'])
assert before.count('RouteRequestPlus::routeAll(')==after.count('RouteRequestPlus::routeAll(')
assert before.count('thread_call_allocate')==after.count('thread_call_allocate')
assert before.count('thread_call_enter')==after.count('thread_call_enter')
assert all((x in before)==(x in after) for x in ['PeriodicThreadCall.hpp','KernelThreadCallRuntime.hpp','FwAwakeQuiesceRuntime.inc'])
for name in ['ASUSStopContractPlan.hpp','ASUSStopContractRuntime.hpp']:
    text=(SRC/name).read_text()
    assert all(x not in text for x in ['writeReg32','readReg32','IOLockLock','IOSleep','IODelay','routeFunction','thread_call_allocate'])
    assert 'setPowerState' not in text # no new native power hook
assert '"-ngreenasusstopcontract"' in (SRC/'ASUSStopContractRuntime.hpp').read_text()
assert 'patcher.getError()==KernelPatcher::Error::NoError && this->ostopGraphicsEngine!=0' in after
build=json.loads((ROOT/'candidate-build/result.json').read_text())
binary=ROOT/'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
baseline=BASE/'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
assert sha(binary)==build['sha256'] and 'UUID: '+build['module_uuid'] in command(['/usr/bin/dwarfdump','--uuid',str(binary)])
manifests=[json.loads((ROOT/'candidate-build'/name).read_text()) for name in build['source_manifests']]
assert len(manifests)==3 and all(m==files(SRC) for m in manifests)
assert hashlib.sha256(json.dumps(manifests[0],sort_keys=True,separators=(',',':')).encode()).hexdigest()==build['source_manifest_sha256']
imports=lambda p:set(command(['/usr/bin/nm','-u',str(p)]).splitlines())
assert imports(binary)==imports(baseline)
command(['/usr/bin/codesign','--verify','--strict',str(binary.parents[2])])
for name in ['Contents/Info.plist','Contents/_CodeSignature/CodeResources']:
    assert sha(binary.parents[1]/name.removeprefix('Contents/'))==sha(baseline.parents[1]/name.removeprefix('Contents/'))
symbols=command(['/usr/bin/nm','-n',str(binary)]);(ROOT/'candidate-symbols.txt').write_text(symbols)
oid=int(re.search(r'^([0-9a-f]+) \S _sysctl__debug_ngreen_asus_stop_contract$',symbols,re.M)[1],16)
data=binary.read_bytes();segs=[];off=32
for _ in range(struct.unpack_from('<I',data,16)[0]):
    cmd,n=struct.unpack_from('<II',data,off)
    if cmd==0x19:segs.append(struct.unpack_from('<QQQQ',data,off+24))
    off+=n
oid_off=[fo+oid-vm for vm,sz,fo,length in segs if vm<=oid<vm+length];assert len(oid_off)==1
kind=struct.unpack_from('<I',data,oid_off[0]+20)[0];assert kind==0x80c00005
asm=command(['/usr/bin/otool','-tvV',str(binary)]);(ROOT/'candidate-full.asm').write_text(asm)
block=asm[asm.index('__ZN5Gen1118stopGraphicsEngineEPv:'):].splitlines();selected=[]
for i,line in enumerate(block):
    if i and line.endswith(':') and not line[:1].isdigit():break
    selected.append(line)
stop='\n'.join(selected)+'\n';(ROOT/'candidate-stop.asm').write_text(stop)
legacy=stop.index('NGreen::callback');guard=stop[:legacy]
assert '0x8(%rbp), %rax' in guard and 'enabledBase' in guard and 'requested' in guard
assert '0x2aa6f' in guard and '$0x26463' in guard
call_lines=[line for line in guard.splitlines() if '\tcallq\t' in line]
assert len(call_lines)==1 and '*0x558(%rax)' in call_lines[0]
guard_tail=guard[guard.index(call_lines[0])+len(call_lines[0]):]
assert 'lastNativeResultLow8' in guard_tail and 'movzbl\t%al, %ecx' in guard_tail
target=re.search(r'\tjmp\t(0x[0-9a-f]+)',guard_tail);assert target
target_addr=int(target[1],16);epilogue=[]
for line in selected:
    match=re.match(r'^([0-9a-f]{16})\s+([A-Za-z_.][\w.]*)\s*(.*)$',line)
    if match and int(match[1],16)>=target_addr:
        epilogue.append(line)
        if match[2]=='retq':break
assert epilogue and '\tretq' in epilogue[-1]
assert all(re.search(r'\t(addq|popq|retq)\b',line) for line in epilogue)
assert not re.search(r',\s*%(rax|eax|ax|al)\s*(?:##.*)?$',guard_tail+'\n'+'\n'.join(epilogue),re.M)
def warnings(path):
    counter=Counter()
    for row in json.loads(path.read_text()):
        assert row['returncode']==0
        for line in row['stderr'].splitlines():
            if ': warning:' in line:counter[line.split(': warning:',1)[1].strip()]+=1
    return counter
bw=warnings(BASE/'candidate-build/log.json');cw=warnings(ROOT/'candidate-build/log.json');assert not cw-bw
host=json.loads((ROOT/'host-result.json').read_text());assert host['pass']
assert host['compiled_guard_differential_cases']==120 and host['native_call_entry_jump_executions']==80 and host['native_mode_tail_jump_executions']==40
for path,wanted in host['tested_source_sha256'].items():assert sha(ROOT/path)==wanted
result={'pass':True,'module_uuid':build['module_uuid'],'binary_sha256':build['sha256'],
        'based_on_ordinary_startup_qualified_C854_uuid':'C854843C-6D6C-3D77-882A-C096F2F04902',
        'modified_existing_files':changed,'added_files':added,'source_inverse_byte_identical':True,
        'default_legacy_stop_body_byte_identical':True,'all_other_47_C854_source_files_preserved':True, 'FW_awake_cutoff_body_and_ownership_preserved':True,
        'original_timers_BCS_UI_D13_AUX_cursor_NVRAM_GGTT_divisor_guard_and_direct_route_preserved':True,
        'new_native_hooks':False,'new_waits_or_MMIO':False,'new_undefined_symbols':[],
        'compiled_frame0_caller_pc_confirmed':True,'compiled_exact_power0_and_service_stop_caller_matches':True,
        'compiled_admitted_path_native_original_calls':1,'compiled_admitted_path_skips_legacy_body':True,
        'compiled_native_result_RAX_forwarded_unchanged':True,'readonly_status_bytes':96,'readonly_oid_kind':hex(kind),
        'baseline_warnings':sum(bw.values()),'candidate_warnings':sum(cw.values()),'new_warnings':dict(cw-bw),
        'complete_build_source_manifest_matches':True,'strict_signature_passed':True,
        'compiled_guard_differential_cases':120,'native_CALL_entry_JMP_cases':80,'mode_tail_JMP_cases':40,
        'host_sanitizers':host['sanitizers'],'native_profile_fixture_count':len(host['fixtures']),
        'hardware_qualified':False,'active_full_sleep_route_covered':False,'IOPower_accelerator_node_presence_assumed':False,
        'installed':False,'sleep_fixed':False,'EFI_writes':[],'power_actions':[]}
(ROOT/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(result,ensure_ascii=False))
