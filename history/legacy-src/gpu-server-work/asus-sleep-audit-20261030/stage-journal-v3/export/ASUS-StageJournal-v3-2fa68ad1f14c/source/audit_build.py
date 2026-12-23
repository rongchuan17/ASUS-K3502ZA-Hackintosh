"""Audit final isolated images, source contracts and late call graph. No live kernel access."""
from pathlib import Path
import bisect
import hashlib
import json
import re
import struct
import subprocess
import uuid

ROOT=Path(__file__).resolve().parent
BUILD=ROOT/'build';NATIVE=ROOT.parent/'capture-channel-audit/late-stage-20261031'
binary=BUILD/'ASUSStageJournal.kext/Contents/MacOS/ASUSStageJournal'
reader=BUILD/'AsusStageJournalRead.efi'
def command(argv):return subprocess.run(argv,capture_output=True,text=True,check=True).stdout
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def defined(p):return set(command(['nm','-gjU',str(p)]).splitlines())
native_symbols=defined(NATIVE/'kernel-KC-view.macho')
lilu=ROOT.parents[1]/'asus-upgrade-latest/build/deps/Lilu.kext/Contents/MacOS/Lilu'
backup_lilu=ROOT/'backup/EFI/OC/Kexts/Lilu.kext/Contents/MacOS/Lilu'
sdk_lilu=lilu
lilu=backup_lilu
undefined=set(line.strip() for line in command(['nm','-u',str(binary)]).splitlines() if line.strip())
assert not undefined-(native_symbols|defined(lilu))
raw=binary.read_bytes();off=32;segments=[];module_uuid=None
assert struct.unpack_from('<I',raw,12)[0]==11
for _ in range(struct.unpack_from('<I',raw,16)[0]):
    kind,size=struct.unpack_from('<II',raw,off)
    if kind==0x19:
        name=raw[off+8:off+24].rstrip(b'\0').decode();prot=struct.unpack_from('<I',raw,off+60)[0]
        assert not (prot&2 and prot&4);segments.append({'name':name,'initial_protection':prot})
    if kind==0x1b:module_uuid=str(uuid.UUID(bytes=raw[off+8:off+24])).upper()
    off+=size
assert module_uuid
dis=command(['/usr/bin/objdump','-d',str(binary)]);(BUILD/'module-disassembly.txt').write_text(dis)
pe_dis=command(['/usr/bin/objdump','-d',str(reader)]);(BUILD/'reader-disassembly.txt').write_text(pe_dis)
bad={'inb','inw','inl','outb','outw','outl','wbinvd','wrmsr','rdmsr','cli','sti','hlt','swapgs'}
instructions={};current=None
for line in dis.splitlines():
    m=re.match(r'^([0-9a-f]+) <([^>]+)>:',line)
    if m:current=m[2];instructions[current]=[];continue
    if current and re.match(r'^\s*[0-9a-f]+:',line):instructions[current].append(line)
late_names=[]
for name in instructions:
    if any(key in name for key in ['wrapSleep','wrapIdle','wrapCallback','wrapRTC','wrapLegacy','wrapExtended','wrapHWWrite','wrapWrite','5event','flushOwned']) or name in ['_jr_append','_emit','_jr_crc']:
        late_names.append(name)
assert len(late_names)>=13,late_names
allowed=set(late_names)
late_calls={};native_forward_calls={}
for name in late_names:
    lines=instructions[name];calls=[];indirect=0
    for line in lines:
        if re.search(r'\b(?:xmm|ymm|zmm|mm)[0-9]+\b',line):raise AssertionError('SIMD/MMX in late code '+name)
        m=re.match(r'^\s*[0-9a-f]+:\s+(?:[0-9a-f]{2}\s+)+([a-zA-Z0-9_.]+)',line)
        if m:assert m[1] not in bad,(name,line)
        if '\tcall' in line:
            if '*' in line.split('##')[0]:indirect+=1;continue
            target=re.search(r'<([^>]+)>',line)
            if target:
                called=target[1].split('+')[0];assert called in allowed,(name,called,line);calls.append(called)
            else:
                assert '*' in line,(name,line);indirect+=1
    late_calls[name]={'direct':calls,'indirect':indirect}
    if 'wrap' in name:
        # Optimisation can duplicate a call site into exclusive branches. Audit complete paths.
        nodes=[]
        for line in lines:
            match=re.match(r'^\s*([0-9a-f]+):\s+(?:[0-9a-f]{2}\s+)+([A-Za-z0-9_.]+)\s*(.*)',line)
            if match:nodes.append((int(match[1],16),match[2],match[3]))
        index={row[0]:i for i,row in enumerate(nodes)};todo=[(0,0)];seen=set();returns=0
        while todo:
            i,count=todo.pop()
            if (i,count) in seen:continue
            seen.add((i,count));assert i<len(nodes),(name,'fell out of function')
            _,op,operand=nodes[i]
            if op.startswith('call') and '*' in operand.split('##')[0]:count+=1
            assert count<=1,(name,'multiple original calls on a path')
            if op.startswith('ret'):assert count==1,(name,'path omits original');returns+=1;continue
            if op.startswith('j'):
                target=re.match(r'0x([0-9a-f]+)',operand);assert target,(name,op,operand)
                target=int(target[1],16);assert target in index,(name,'jump out of wrapper',hex(target))
                todo.append((index[target],count))
                if op.startswith('jmp'):continue
            todo.append((i+1,count))
        assert returns
        native_forward_calls[name]={'static_indirect_sites':indirect,'all_return_paths_forward_once':True,'return_nodes':returns}
for disassembly in (dis,pe_dis):
    names=re.findall(r'^\s*[0-9a-f]+:\s+(?:[0-9a-f]{2}\s+)+([A-Za-z0-9_.]+)',disassembly,re.M)
    assert not set(names)&bad
su=[]
for name in ('Observer.su','Journal.su'):
    for line in (BUILD/name).read_text().splitlines():
        label,n,kind=line.rsplit('\t',2)
        if any(word in label for word in ['wrapSleep','wrapIdle','wrapCallback','wrapRTC','wrapLegacy','wrapExtended','wrapHWWrite','wrapWrite','5event','flushOwned',':jr_append',':emit',':jr_crc']):
            assert kind=='static' and int(n)<=128;su.append({'function':label,'bytes':int(n)})
assert len(su)>=13 and sum(x['bytes'] for x in su)<512
pe=reader.read_bytes();pos=struct.unpack_from('<I',pe,60)[0];opt=pos+24
assert pe[pos:pos+4]==b'PE\0\0' and struct.unpack_from('<H',pe,opt+68)[0]==10
assert struct.unpack_from('<II',pe,opt+112+8)==(0,0) and struct.unpack_from('<II',pe,opt+112+5*8)[0]!=0
checks=json.loads((ROOT/'checks/all-checks.json').read_text());assert all(row['status']==0 for row in checks)
src=(ROOT/'Observer.cpp').read_text();assert 'onPatcherLoadForce' not in src and 'onKextLoadForce' not in src
for name in ('IOPMSleepSystem','pmset','IOConnectCallMethod','IOPMRequestSysWake','PE_halt_restart'):
    assert not any(name in value for value in undefined)
result={'module_uuid':module_uuid,'module_sha256':sha(binary),'reader_sha256':sha(reader),
        'lilu_sdk_binary_matches_baseline':sha(lilu)==sha(sdk_lilu),'lilu_sha256':sha(lilu),
        'lilu_sdk_binary_sha256':sha(sdk_lilu),'lilu_imports_exist_in_actual_baseline':True,
        'lilu_abi_check':json.loads((ROOT/'checks/actual-lilu-abi.json').read_text()),'undefined_symbols':len(undefined),
        'missing_from_native_kernel_and_exact_lilu':[], 'kpi_symbol_set_hardware_load_qualified':False,
        'segments':segments,'late_call_graph':late_calls,'native_forward_calls_per_wrapper':native_forward_calls,
        'late_stack_frames':su,'conservative_sum_of_listed_late_frames':sum(x['bytes'] for x in su),
        'native_stack_usage_not_included':True,'no_late_simd_or_mmio_port_privileged_power_instructions':True,
        'installed':False,'hardware_qualified':False,'sleep_authorized':False,'power_actions':[]}
(ROOT/'build-audit.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:result[k] for k in ('module_uuid','undefined_symbols','conservative_sum_of_listed_late_frames','installed','hardware_qualified')}))
