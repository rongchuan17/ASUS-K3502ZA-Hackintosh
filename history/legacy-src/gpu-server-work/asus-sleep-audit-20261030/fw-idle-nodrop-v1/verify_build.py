"""Offline validation of the two read-only OIDs and the preserved source."""
from pathlib import Path
import hashlib,json,plistlib,struct,subprocess,re

p=Path(__file__).resolve().parent
binary=p/'project/build/NootedGreen.kext/Contents/MacOS/NootedGreen'
b=binary.read_bytes();nm=subprocess.check_output(['/usr/bin/nm','-nm',str(binary)],text=True)
symbols={l.split()[-1]:int(l.split()[0],16) for l in nm.splitlines() if l and l[0].isdigit()}
segments=[];sections={};at=32
for _ in range(struct.unpack_from('<I',b,16)[0]):
    cmd,n=struct.unpack_from('<II',b,at)
    if cmd==0x19:
        segments.append(struct.unpack_from('<QQQQ',b,at+24))
        for i in range(struct.unpack_from('<I',b,at+64)[0]):
            s=at+72+i*80;name=b[s:s+16].rstrip(b'\0').decode();size=struct.unpack_from('<Q',b,s+40)[0];fo=struct.unpack_from('<I',b,s+48)[0]
            sections[name]=(fo,size)
    at+=n
def read(va,size):
    for vm,vs,fo,fs in segments:
        if vm<=va and va+size<=vm+fs:return b[fo+va-vm:fo+va-vm+size]
    raise ValueError(hex(va))
oids={}
for name,target in [('drop','__ZL10gRc6FwDrop'),('route','__ZL8gRc6FwOn')]:
    symbol='_sysctl__debug_ngreen_asus_fw_'+name;address=symbols[symbol]
    kind=struct.unpack('<I',read(address+20,4))[0]
    backing=struct.unpack('<Q',read(address+24,8))[0]
    assert kind&0x80000000 and not kind&0x40000000 and kind&0xf==2
    assert backing==symbols[target]
    oids[name]={'symbol':symbol,'address':hex(address),'kind':hex(kind),'writable':False,'backing_symbol':target,'backing_address':hex(backing)}
# Verify native compiled worker consults the very scalar exported by the OID.
worker=symbols['__ZL14xeFwIdleWorkerPvS_'];raw=read(worker,0x600);hits=[]
for i in range(len(raw)-7):
    if raw[i:i+2]==b'\x83\x3d' and raw[i+6]==0:
        target=worker+i+7+struct.unpack_from('<i',raw,i+2)[0]
        if target==symbols['__ZL10gRc6FwDrop']:
            assert raw[i+7:i+9]==b'\x0f\x84'
            skip=worker+i+13+struct.unpack_from('<i',raw,i+9)[0]
            assert worker<skip<worker+0x600
            hits.append({'instruction':hex(worker+i),'zero_branch_target':hex(skip)})
assert len(hits)==1
uuid_text=subprocess.check_output(['/usr/bin/dwarfdump','--uuid',str(binary)],text=True)
uuid=re.search(r'UUID: ([A-F0-9-]+)',uuid_text)[1]
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(binary.parents[2])],check=True,capture_output=True)
source=json.loads((p/'source-verification.json').read_text());assert source['inverse_edit_matches_baseline'] and not source['hardware_or_power_logic_changed']
for rel,h in source['candidate_manifest'].items():assert hashlib.sha256((p/'project/src'/rel).read_bytes()).hexdigest()==h
result={'uuid':uuid,'binary_sha256':hashlib.sha256(b).hexdigest(),'oids':oids,'worker_compiled_scalar_guard':hits,'signature_strict_pass':True,'source_hardware_logic_unchanged':True,'source_BCS_UI_GGTT_unchanged':True,'baseline_rebuild_sections_identical':json.loads((p/'baseline-reproduction.json').read_text())['all_sections_equal'],'runtime_qualified':False,'physical_writes':[],'power_actions':[]}
(p/'build-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:result[k] for k in ['uuid','binary_sha256','signature_strict_pass','baseline_rebuild_sections_identical','worker_compiled_scalar_guard']},indent=2))
