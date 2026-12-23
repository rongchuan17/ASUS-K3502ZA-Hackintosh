#!/usr/bin/env python3
"""Exact saved-image PM hook profiles; no machine queries or code installation."""
from pathlib import Path
import hashlib,json,re,struct,uuid

OUT=Path(__file__).resolve().parent
AUDIT=OUT.parent
OLD=AUDIT/'worker-pm-audit-20261031'
class Mach:
    def __init__(self,path,wanted):
        self.path=Path(path);self.data=self.path.read_bytes();self.segments=[];self.symbols={}
        assert struct.unpack_from('<I',self.data)[0]==0xfeedfacf
        offset=32;table=None;self.uuid=None
        for _ in range(struct.unpack_from('<I',self.data,16)[0]):
            cmd,size=struct.unpack_from('<II',self.data,offset);assert size>=8
            if cmd==0x19:self.segments.append(struct.unpack_from('<QQQQ',self.data,offset+24))
            if cmd==0x1b:self.uuid=str(uuid.UUID(bytes=self.data[offset+8:offset+24])).upper()
            if cmd==2:table=struct.unpack_from('<IIII',self.data,offset+8)
            offset+=size
        assert self.uuid==wanted and table
        syms,count,strings,bytes_=table
        for i in range(count):
            index,kind,section,desc,value=struct.unpack_from('<IBBHQ',self.data,syms+16*i)
            if index and value:
                start=strings+index;end=self.data.index(b'\0',start,strings+bytes_)
                self.symbols[self.data[start:end].decode()]=value
    def read(self,va,n):
        matches=[off+va-vm for vm,size,off,length in self.segments if vm<=va and va+n<=vm+length]
        assert len(matches)==1,hex(va)
        return self.data[matches[0]:matches[0]+n]
    def call(self,va):
        raw=self.read(va,5);assert raw[0]==0xe8
        return va+5+struct.unpack('<i',raw[1:])[0]

acc=Mach(OLD/'IOAcceleratorFamily2-ANALYSIS-ONLY-KC-view.macho','6C4A16B1-66DC-3A8B-9F0B-D3E027B16EB1')
tgl=Mach(AUDIT.parent/'asus-upgrade-20261029/backup/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics','BA3AA1C0-FE6B-33B3-9D85-73F848394E3D')
prior=json.loads((AUDIT/'worker-pm-repair-20261103/pm-binding/verification.json').read_text())
for image in (acc,tgl):assert hashlib.sha256(image.data).hexdigest()==prior['input_sha256'][str(image.path)]

def instructions(filename):
    text=(OLD/filename).read_text();result=[];label=None
    for line in text.splitlines():
        if line.endswith(':') and not line[:1].isdigit():label=line[:-1]
        m=re.match(r'^([0-9a-fA-F]{16})\s+([A-Za-z_.][\w.]*)\s*(.*?)\s*$',line)
        if m:result.append({'address':int(m[1],16),'mnemonic':m[2],'operands':m[3],'function':label})
    return text,result
asm_acc,ins_acc=instructions('ioaccel-full.asm');asm_tgl,ins_tgl=instructions('tgl-full.asm')
hooks=[]
for image,ins,entry,symbol,prefix in [
    (acc,ins_acc,0x14ba6144,'__ZN22IOGraphicsAccelerator217system_will_sleepEib','554889e5415741564154534189d6'),
    (acc,ins_acc,0x14ba63a0,'__ZN22IOGraphicsAccelerator215system_did_wakeEib','554889e5415741564154534883ec30'),
    (tgl,ins_tgl,0x2a9b6,'__ZN16IntelAccelerator13setPowerStateEmP9IOService','554889e54157415653504989f64889fb'),
    (tgl,ins_tgl,0x263c8,'__ZN16IntelAccelerator4stopEP9IOService','554889e54157415653504989f64989ff'),
]:
    assert image.symbols[symbol]==entry
    raw=bytes.fromhex(prefix);assert image.read(entry,len(raw))==raw
    entries=[x for x in ins if entry<=x['address']<entry+len(raw)]
    assert entries and entries[0]['address']==entry
    widths={}
    for width in (5,6,14):
        # Saved disassembler instruction boundaries are independently checked
        # against the exact prefix and known next boundary below.
        end=min(x['address'] for x in ins if x['address']>=entry+width)
        widths[str(width)]=end-entry
        assert end<=entry+len(raw)
    for x in entries:
        assert '%rip' not in x['operands'] and not re.match(r'^(j|call|ret|loop)',x['mnemonic'])
    inward=[];indirect=0;unresolved=0;entry_edges=[]
    for x in ins:
        if not re.match(r'^(j\w*|call\w*|loop\w*)$',x['mnemonic']):continue
        op=x['operands'].split('##',1)[0].strip();token=op.split()[0] if op else ''
        if token.startswith('*'):indirect+=1;continue
        target=int(token,16) if token.startswith('0x') else image.symbols.get(token)
        if target is None:unresolved+=1;continue
        if target==entry:entry_edges.append({'site':hex(x['address']),'function':x['function']})
        if entry<target<entry+len(raw):inward.append({'site':hex(x['address']),'target':hex(target)})
    inner_symbols={s:hex(v) for s,v in image.symbols.items() if entry<v<entry+len(raw)}
    assert not inward and not inner_symbols
    hooks.append({'uuid':image.uuid,'entry':hex(entry),'runtime_image_relative_offset':hex(entry-(0x14b65000 if image is acc else 0)),
                  'symbol':symbol,'prefix':prefix,'prefix_instruction_offsets':[x['address']-entry for x in entries],
                  'Auto_route_minimum_bytes_to_whole_prefix':widths,'known_direct_entry_edges':entry_edges,
                  'direct_interior_edges':inward,'interior_symbols':inner_symbols,
                  'RIP_relative_or_control_transfer_in_prefix':False,'unsolved_indirect_transfers':indirect,'unsolved_direct_operands':unresolved})

checks=[]
def exact(image,va,wanted,meaning):
    assert image.read(va,len(bytes.fromhex(wanted))).hex()==wanted,(hex(va),meaning)
    checks.append({'uuid':image.uuid,'address':hex(va),'bytes':wanted,'meaning':meaning})
def call(image,va,target,meaning):
    assert image.call(va)==target
    checks.append({'uuid':image.uuid,'address':hex(va),'target':hex(target),'meaning':meaning})

exact(acc,0x14ba616f,'4585f60f842e010000','outer WillSleep bool=false bypasses native sleep')
call(acc,0x14ba618e,0x10012,'true WillSleep acquires accelerator+88 after proposed entry gate')
exact(acc,0x14ba61cf,'ff90d8090000','true WillSleep invokes TGL systemWillSleep under +88')
exact(acc,0x14ba6216,'83c801','true WillSleep sets sleeping flag after TGL callback')
call(acc,0x14ba627c,0x10018,'true WillSleep releases accelerator+88 before return')
exact(acc,0x14ba63cf,'4585f60f84bf000000','outer DidWake bool=false bypasses native wake')
exact(acc,0x14ba642c,'ff90e0090000','true DidWake invokes TGL systemDidWake under +88')
exact(acc,0x14ba6438,'83e0fe','true DidWake clears sleeping flag after native wake')
call(acc,0x14ba6573,0x10018,'true DidWake releases accelerator+88 before return')
exact(acc,0x14ba6497,'488bbb78030000','false DidWake begins FB notification only, no native wake')
exact(tgl,0x2a9c6,'4883fe020f84ab000000','power ordinal2 enters native on branch')
exact(tgl,0x2a9d0,'4d85f60f8561010000','only power ordinal0 enters native off branch')
exact(tgl,0x2a9d9,'4883bb8012000000','power0 tests prior native power state')
exact(tgl,0x2aa0e,'e800000000','power0 acquires accelerator+88 via external IOLockLock relocation')
exact(tgl,0x2aa45,'ff9018010000','power0 invokes scheduler systemWillSleep')
call(tgl,0x2aa62,tgl.symbols['__ZN17IGInterruptBridge15systemWillSleepEv'],'power0 interrupt bridge systemWillSleep')
call(tgl,0x2aa6a,0x267ac,'power0 stops graphics engine after scheduler/bridge sleep')
exact(tgl,0x2aa7b,'4883bb8012000000','power2 enters hardware start only from prior power0')
exact(tgl,0x2aab3,'e800000000','power2 acquires accelerator+88 via external IOLockLock relocation')
exact(tgl,0x2aaea,'ff9020010000','power2 invokes scheduler systemDidWake')
call(tgl,0x2aaf7,tgl.symbols['__ZN17IGInterruptBridge13systemDidWakeEv'],'power2 interrupt bridge systemDidWake')
call(tgl,0x2aaff,0x25100,'power2 calls startGraphicsEngine containing pre-return stamps')
exact(tgl,0x2ab04,'488bbb88000000','start return immediately goes to lock wakeup; native does not test its result')
exact(tgl,0x2ab35,'e800000000','power2 releases accelerator+88 before returning')
exact(tgl,0x2ab3a,'4c89b38012000031c0','all ordinals store native power state and return success unconditionally')
for va in (0x25df4,0x25e10,0x25e2c):call(tgl,va,0x4c506,'native start submits stamp before returning')
exact(tgl,0x28997,'75ec','inner TGL DidWake backward branch targets 28985 inside long-jump prefix; avoid this hook')

# stopGraphicsEngine is shared by power, teardown and paired mode changes.
stop_edges=[]
for x in ins_tgl:
    if not re.match(r'^(j\w*|call\w*)$',x['mnemonic']):continue
    token=x['operands'].split('##',1)[0].strip().split()[0]
    if token.startswith('*'):continue
    target=int(token,16) if token.startswith('0x') else tgl.symbols.get(token)
    if target==0x267ac:stop_edges.append({'site':hex(x['address']),'function':x['function'],'kind':x['mnemonic']})
assert {int(x['site'],16) for x in stop_edges}=={0x2645e,0x2aa6a,0x7deae}
call(tgl,0x2645e,0x267ac,'IOService stop uses the same engine-stop entry as PM and mode changes')
exact(tgl,0x7deae,'e9f988faff','displayModeWillChange tailcalls engine stop; do not classify as power0')
exact(tgl,0x7dec0,'e93b72faff','paired displayModeDidChange tailcalls engine start')
exact(tgl,0x2aa6f,'c683541c000000','power0 clears native state1c54 after engine stop')
exact(tgl,0x2ab20,'ff9058080000','power0/power2 continue native trace-unlock callback after engine transition')
exact(tgl,0x2ab29,'e800000000','power0/power2 continue native unlock_busy after engine transition')
exact(tgl,0x2684f,'e800000000','native stop disables accelerator via external disableAccelerator relocation')
exact(tgl,0x2685b,'b001','native stop returns bool true after interrupt bridge and accelerator disable')
scheduler_base=tgl.symbols['__ZTV11IGScheduler'];scheduler5=tgl.symbols['__ZTV12IGScheduler5']
assert struct.unpack('<Q',tgl.read(scheduler_base+16+0x118,8))[0]==0x56844
assert struct.unpack('<Q',tgl.read(scheduler5+16+0x118,8))[0]==0x3913c
exact(tgl,0x39148,'ffa028010000','scheduler5 WillSleep tailcalls base scheduler WillSleep vtable')
exact(tgl,0x56863,'ff9018020000','base scheduler WillSleep cancels its native timer through vslot218')
exact(tgl,0x56873,'ff9058010000','base scheduler WillSleep disables its native event source through vslot158')
exact(tgl,0x56879,'48c7835004000000000000','base scheduler WillSleep clears scheduler450')
call(tgl,0x4ab2d,tgl.symbols['__ZN19IGAccelEventMachine15finishAllStampsEj'],'interrupt bridge WillSleep finishes all stamps before disabling IRQ bridge')
native_will_direct_stop=[e for e in stop_edges if e['function'] in ['__ZN16IntelAccelerator15systemWillSleepEv','__ZN12IGScheduler515systemWillSleepEv','__ZN11IGScheduler15systemWillSleepEv','__ZN17IGInterruptBridge15systemWillSleepEv']]
assert not native_will_direct_stop

source=AUDIT/'ggtt-direct-repair-20261103/project/src/NootedGreen/kern_gen11.cpp'
text=source.read_text()
assert 'unsigned long Gen11::startGraphicsEngine(void *that)' in text
assert 'unsigned long ret = FunctionCast(startGraphicsEngine, callback->ostartGraphicsEngine)(that);' in text
assert 'return ret;' in text[text.index('unsigned long Gen11::startGraphicsEngine(void *that)'):text.index('// Minimal pre-start safety:')]
stop_body=text[text.index('unsigned long Gen11::stopGraphicsEngine(void *that)'):text.index('void *  Gen11::IGHardwareBlit3DContextoperatornew')]
original_at=stop_body.index('unsigned long ret = FunctionCast(stopGraphicsEngine, callback->ostopGraphicsEngine)(that);')
assert 'writeReg32(RING_CTL(RENDER_RING_BASE), v155SavedRcsCtl | 1)' in stop_body[original_at:]
assert 'writeReg32(RING_CONTEXT_STATUS_PTR(RENDER_RING_BASE)' in stop_body[original_at:]
assert 'writeReg32(RING_EMR(RENDER_RING_BASE), 0xFFFFFFFF)' in stop_body[original_at:]

result={'passed':True,'identities':{str(x.path):{'uuid':x.uuid,'sha256':hashlib.sha256(x.data).hexdigest()} for x in (acc,tgl)},
        'hook_profiles':hooks,'ordering_checks':checks,'ordering_check_count':len(checks),
        'recommended_first_scope':'only custom worker admission/drain; leave existing synchronous/native and direct LRCA paths operational',
        'outer_bool_false_is_not_resume_certificate':True,'setPowerState_return0_and_power2_not_success_certificate':True,
        'native_start_first_stamp_requires_existing_synchronous_LRCA_path':True,
        'direct_stop_callers':stop_edges,'native_TGL_WillSleep_has_direct_stop_call':False,
        'baseline_stop_wrapper_unconditionally_reenables_saved_RCS_after_native_stop':True,
        'power0_stop_return_must_continue_original_power_function_tail':True,
        'recommended_stop_reason_scope':'same accelerator + calling thread inside native setPowerState(ordinal0); separate IOService stop teardown reason; ordinary displayModeWill/DidChange remains unchanged',
        'source_start_wrapper_preserves_native_return':True,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
        'absence_of_accelerator88_at_outer_entry_proven':True,'absence_of_all_other_caller_locks_proven':False,
        'complete_wait_dependency_audit_done':False,'automatic_worker_resume_qualified':False,
        'limits':['Known direct edge scan is bounded to each saved image __text and its symbols. Indirect targets and other images are not solved.',
                  'Saved otool output is checked at exact byte profiles; no new hook has executed in kernel.',
                  'This proves placement and native ordering, not GPU idle, global PTE serialization, or universal safe cancel_wait context.',
                  'A successful start token must be captured in the existing start wrapper within the same power epoch; setPowerState discards its result.',
                  'Cancelled sleep without ordinal0/ordinal2 needs a separate preserved-awake proof or must stay closed; bool=false notifications do not provide it.'],
        'machine_queries':[],'physical_EFI_writes':[],'power_actions':[]}
(OUT/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
selected=[]
for name,asm,lo,hi in [('outer-sleep',asm_acc,0x14ba6144,0x14ba63a0),('outer-wake',asm_acc,0x14ba63a0,0x14ba65ac),('native-power',asm_tgl,0x2a9b6,0x2ab4e),('inner-pm',asm_tgl,0x28916,0x289dc)]:
    selected.append('\n# '+name)
    for line in asm.splitlines():
        m=re.match(r'^([0-9a-fA-F]{16})\s',line)
        if m and lo<=int(m[1],16)<hi:selected.append(line)
(OUT/'native-ordering.asm').write_text('\n'.join(selected)+'\n')
print(json.dumps({'passed':True,'hook_profiles':len(hooks),'ordering_checks':len(checks),'automatic_resume_qualified':False}))
