from pathlib import Path
import hashlib
import json
import re
import struct
import subprocess
import uuid
from decode_result import DESC, pattern, committed

root=Path(__file__).resolve().parent
build=root/'build'
def output(args):return subprocess.run(args,capture_output=True,text=True,check=True).stdout
binary=build/'ASUSJournalWrite.kext/Contents/MacOS/ASUSJournalWrite'
undefined=set(output(['nm','-u',str(binary)]).splitlines())
native=root.parent/'capture-channel-audit/late-stage-20261031/kernel-KC-view.macho'
native_symbols={line.split()[-1] for line in output(['nm','-gjU',str(native)]).splitlines() if line.strip()}
missing=sorted(undefined-native_symbols)
if missing:raise RuntimeError('symbols missing from native image: '+repr(missing))
baseline=Path('/Volumes/OC/EFI/OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen')
baseline_undefined=set(output(['nm','-u',str(baseline)]).splitlines())
(build/'undefined-symbols.txt').write_text('\n'.join(sorted(undefined))+'\n')
data=binary.read_bytes();assert struct.unpack_from('<I',data)[0]==0xfeedfacf and struct.unpack_from('<I',data,12)[0]==11
offset=32;segments=[];module_uuid=None
for _ in range(struct.unpack_from('<I',data,16)[0]):
    command,size=struct.unpack_from('<II',data,offset)
    if command==0x19:
        name=data[offset+8:offset+24].rstrip(b'\0').decode();maxp,initial=struct.unpack_from('<ii',data,offset+56)
        assert not (initial&2 and initial&4);segments.append({'name':name,'max':maxp,'initial':initial})
    if command==0x1b:module_uuid=str(uuid.UUID(bytes=data[offset+8:offset+24])).upper()
    offset+=size
assert module_uuid
for role,path in [('writer',binary),('reader',build/'AsusKernelJournalRead.efi')]:
    assembly=output(['/usr/bin/objdump','-d',str(path)]);(build/(role+'-disassembly.txt')).write_text(assembly)
    mnemonics=re.findall(r'^\s*[0-9a-f]+:\s+(?:[0-9a-f]{2}\s+)+([A-Za-z0-9_.]+)',assembly,re.M)
    bad={'inb','inw','inl','outb','outw','outl','wbinvd','wrmsr','rdmsr','cli','sti','hlt'}
    assert not set(mnemonics)&bad
    if role=='writer':assert {'cpuid','clflush','mfence'}<=set(mnemonics)
reader=(build/'AsusKernelJournalRead.efi').read_bytes();pe=struct.unpack_from('<I',reader,60)[0];opt=pe+24
assert reader[pe:pe+4]==b'PE\0\0' and struct.unpack_from('<H',reader,opt+68)[0]==10
assert struct.unpack_from('<II',reader,opt+112+8)==(0,0) and struct.unpack_from('<II',reader,opt+112+5*8)[0]!=0
fixture=(root/'checks/proof-host-mock-only.bin').read_bytes();assert fixture[:8]==b'MOCKONLY'
descriptor=fixture[8:72];page=fixture[72:]
case=json.loads((root/'case.json').read_text());assert page==pattern(case['case_uuid']) and committed(descriptor)
assert DESC.unpack(descriptor)[3]==uuid.UUID(case['case_uuid']).bytes
raw=native.read_bytes();offset=32;segs=[]
for _ in range(struct.unpack_from('<I',raw,16)[0]):
    command,size=struct.unpack_from('<II',raw,offset)
    if command==0x19:
        vm,_,fo,fs=struct.unpack_from('<QQQQ',raw,offset+24);segs.append((vm,fo,fs))
    offset+=size
def read_at(address,length):
    for vm,fo,fs in segs:
        if vm<=address and address+length<=vm+fs:return raw[fo+address-vm:fo+address-vm+length]
    raise ValueError(hex(address))
checks={0xffffff80004e34e8:'488b050917e600',0xffffff80004e34f9:'0f20db',
        0xffffff80004e3502:'0f22d8',0xffffff80004e3510:'e8fb6be0ff',0xffffff80002ea1c4:'ffd6'}
for address,wanted in checks.items():assert read_at(address,len(bytes.fromhex(wanted))).hex()==wanted
result={'module_uuid':module_uuid,'module_sha256':hashlib.sha256(data).hexdigest(),
        'reader_sha256':hashlib.sha256(reader).hexdigest(),'native_kernel_view_sha256':hashlib.sha256(raw).hexdigest(),
        'undefined_symbols':len(undefined),'missing_from_exact_native_image':missing,
        'not_already_imported_by_running_ng':sorted(undefined-baseline_undefined),
        'kpi_symbol_set_load_resolution':'not claimed; native symbol presence and existing imports are evidence, ordinary boot qualification remains required',
        'segments':segments,'kernel_to_python_pattern_matches':True,'native_cr3_boundary_bytes_verified':len(checks),
        'native_context_finding':'On the audited acpi_sleep_kernel branch CR3 is switched to IdlePML4 before acpi_sleep_cpu invokes its callback; the actual failed sleep state and buffer mapping there remain unobserved.',
        'pm_hooks_installed':False,'hardware_tested':False,'late_context_mapping_qualified':False,'installed':False}
(root/'build-audit.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:result[k] for k in ['module_uuid','undefined_symbols','missing_from_exact_native_image','not_already_imported_by_running_ng','native_cr3_boundary_bytes_verified','hardware_tested']}))
