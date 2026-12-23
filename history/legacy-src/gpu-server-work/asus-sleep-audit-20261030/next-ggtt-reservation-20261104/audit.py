"""Pinned native GGTT0 writers and the real framebuffer VA0 consumer.

Reads saved binaries/source only. No machine query, code load or power action.
"""
from pathlib import Path
import ast, hashlib, json, re, struct, uuid

OUT=Path(__file__).resolve().parent
AUDIT=OUT.parent
WORK=AUDIT.parent
tree=ast.parse((AUDIT/'worker-pm-repair-20261103/pm-binding/audit.py').read_text())
cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Mach')
scope={'Path':Path,'struct':struct,'uuid':uuid}
exec(compile(ast.Module(body=[cls],type_ignores=[]),'<pure saved-image reader>','exec'),scope)
Mach=scope['Mach']
base=WORK/'asus-upgrade-20261029/backup/Library/Extensions'
inputs={
 'fb':('AppleIntelTGLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelTGLGraphicsFramebuffer','B96A8448-9D17-3F78-B76D-15A0B359A9A0','285ee7a9c3d6c9a9647013f44fb40f312b1cb42879974ef0542544cf049442b5'),
 'tgl':('AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics','BA3AA1C0-FE6B-33B3-9D85-73F848394E3D','1b2f5aa3131f9b909fe984877e41d5ebcdb2837572b45e1e901a72a6271515a2'),
 'hook':('HookCase.kext/Contents/MacOS/HookCase','A9C5424D-F9B7-3990-9355-4E2CCBD1F870','6d0472f847ac60d9f163139f9936081a6a05d3eb51a4fa55122bded69a6fe148')}
images={}
for name,(relative,uid,digest) in inputs.items():
    m=Mach(base/relative)
    assert m.uuid==uid and hashlib.sha256(m.data).hexdigest()==digest
    images[name]=m
checks=[]
def exact(name,va,raw,meaning):
    m=images[name]
    assert m.read(va,len(bytes.fromhex(raw))).hex()==raw,(name,hex(va))
    checks.append({'image':name,'uuid':m.uuid,'address':hex(va),'bytes':raw,'meaning':meaning})
def call(name,va,to,meaning):
    assert images[name].call(va)==to
    checks.append({'image':name,'address':hex(va),'target':hex(to),'meaning':meaning})

exact('tgl',0xec11,'48c783a000000000000000','initSegments: stolen/global segment A0.start=0')
exact('tgl',0xec1c,'4c89b3a8000000','A8.length=stolenBytes')
exact('tgl',0xec37,'4c89b3b0000000','B0.start=stolenBytes')
exact('tgl',0xec3e,'488983b8000000','B8.length=apertureLength-stolenBytes')
exact('tgl',0xecf1,'488db3a0000000','initGlobalGTT passes A0 stolen/global range')
call('tgl',0xed0a,0x10140,'initGlobalGTT calls global table withOptions')
exact('tgl',0x1027a,'4421d009d883c802894a048902','global initialization preserves physical bits of old PTE, adjusts flags and rewrites high/low')
exact('tgl',0x102ec,'478974cf04438914cf','global dummy tail starts from A0.start+A0.length, not unconditional index0')
exact('tgl',0xfa69,'488b87b0000000488bb7b8000000','ordinary task address allocator uses B0/B8 (not A0)')
exact('tgl',0xf9b9,'488bbbd0000000488bb3d8000000','unified task allocator uses D0/D8, initialized above 0')
exact('tgl',0x13069,'4d85f6742349ffce488b034889df31f64c89f2ff9058010000','withRange(start,length): if start nonzero reserves inclusive [0,start-1]')

exact('fb',0x5b621,'498985a00c000041c685b00c0000','start sets CA0 mapped GTT base and clears saved-valid CB0')
exact('fb',0x5b63e,'83e7f8e800000000498985a80c0000','start allocates CEC rounded-down bytes, stores saved shadow at CA8')
exact('fb',0x63456,'498b86a80c00004885c0','restoreGTT requires CA8 shadow pointer')
exact('fb',0x6346d,'4180beb00c000000','restoreGTT requires CB0 valid flag')
exact('fb',0x6349c,'488b0831d2e830aa0200','restoreGTT loads saved PTE0 into RCX, offset0, calls 4-arg manager writer')
call('fb',0x634a1,0x8ded6,'first restore GTT store uses manager4 overload')
call('fb',0x634d7,0x8ded6,'remaining restore GTT stores use manager4 overload')
exact('fb',0x634e5,'41c686b00c000000','restore clears saved-valid only after loop')
exact('fb',0x63590,'e8879f0200498b8ea80c000048890419','save reads native GTT then stores returned PTE into CA8+index')
exact('fb',0x635a9,'41c686b00c000001','save marks shadow valid after all reads')
call('fb',0x771e8,0x634f8,'hwSaveState calls saveGTT before saving related registers')
call('fb',0x7735e,0x633f6,'hwRestoreState calls restoreGTT, then initPMRegisters')

exact('fb',0x5e1d0,'498dbc24101a0000bec8000000e800000000','FBMemMgr_Init clears table including slot0 GTT base')
exact('fb',0x5e8e5,'498d9c24181a00004531ed4531ff','slot loop begins at slot0 with zero counter/base')
exact('fb',0x5e994,'4c21f048894318c70301000000','slot0 stores current PTE0 physical base and type1, distinct from type3 system-memory remap')
exact('fb',0x6ce1d,'89f0488d04808b84c71c1a0000','GetGTTBase(i) returns table +1A1C+40*i, slot0 base initially0')
call('fb',0x9e532,0x6ce12,'setupScanoutMemory aperture branch consumes GetGTTBase(index)')
exact('fb',0x9e537,'898330430000','native scanout records returned GPU address in framebuffer+4330')

exact('fb',0x8ded6,'554889e5535048ff055def0c00','manager4 entry: first6 plain stack bytes, then RIP-relative counter')
exact('fb',0x8deec,'8b476083c0f84839d8762c48ff056aef0c0048890c1e','alternate-base branch bounds offset and directly stores RCX at base+offset')
exact('fb',0x8df04,'48ff053def0c00488b07488b80380100004889de4889ca4883c4085b5dffe0','same-base branch tailcalls scalar slot138 after proper ABI rearrangement')
exact('hook',0x1bce0,'554889e54883ec3048897df8488975f0','HookCase BaseController writer prefix is pure stack operations through16 bytes')
exact('hook',0x1bd12,'83e90889c94839c8730f488b4de0488b45f0480345e848890848','HookCase writer bounds offset against controller C78-8 then stores at original base+offset')

source=AUDIT/'ggtt-direct-repair-20261103/project/src/NootedGreen/kern_gen11.cpp'
text=source.read_text()
assert text.count('{"__ZN31AppleIntelRegisterAccessManager15WriteRegister32')==2
assert not re.search(r'\{\s*"[^"\n]*WriteRegister64',text)
assert 'if (gDirectRequested) { directLrcaReset(); return; }' in text
assert 'if (gDirectRequested) { directLrcaInit(that); return ret; }' in text

saved_qualification=AUDIT/'fwquiet-stopcontract-20261103/qualify-20261103-210441/runtime.json'
loaded=json.loads(saved_qualification.read_text())['loaded']
assert any('org.smichaud.HookCase (8.0.1) A9C5424D-F9B7-3990-9355-4E2CCBD1F870 ' in line for line in loaded.splitlines())

asm_sources={
 'fb':AUDIT/'fb-full-sleep-route-20261102/fb-analysis.asm',
 'tgl':AUDIT/'worker-pm-audit-20261031/tgl-full.asm',
 'hook':OUT/'HookCase-full.asm'}
chosen={
 'fb':['restoreGTT','saveGTT','hwSaveState','hwRestoreState','FBMemMgr_Init','FBMemMgr_AllocSysMem','FBMemMgr_FreeSysMem','FBMemMgr_GetGTTBase','setupScanoutMemory','hwSetupPAVPCSMemory','WriteRegister64'],
 'tgl':['initSegments','initGlobalGTT','newAddressRangeAllocatorForTask','newUnifiedAddressRangeAllocator','__ZN16IGRangeAllocator9withRange','__ZN25IGHardwareGlobalPageTable15initWithOptions','__ZN25IGHardwareGlobalPageTable8mapRange','__ZN25IGHardwareGlobalPageTable10unmapRange','__ZN25IGHardwareGlobalPageTable13mapRangeDummy'],
 'hook':['__ZN24AppleIntelBaseController15WriteRegister64']}
edges=[]
selected=[]
for image,path in asm_sources.items():
    label=''
    for line in path.read_text().splitlines():
        if line.endswith(':') and not line[:1].isdigit():
            label=line[:-1]
        if any(token in label for token in chosen[image]):
            selected.append(line)
        m=re.match(r'^([0-9a-f]{16})\s+(callq|jmpq?|j[a-z]+)\s+(.*?)\s*$',line)
        if m and image=='fb' and ('WriteRegister64EPVvmy' in m[3]):
            edges.append({'image':image,'caller':label,'site':hex(int(m[1],16)),'instruction':m[2],'target':m[3]})
(OUT/'native-selected.asm').write_text('\n'.join(selected)+'\n')
result={'passed':True,'analysis_only':True,'checks':checks,'check_count':len(checks),
        'identities':{n:{'path':str(m.path),'uuid':m.uuid,'sha256':hashlib.sha256(m.data).hexdigest()} for n,m in images.items()},
        'archived_live_HookCase_UUID_matches_saved_binary':True,
        'ordinary_GFX_task_allocator_excludes_zero_if_stolenBytes_at_least_page':True,
        'all_native_writers_proved_exclude_zero':False,
        'native_FB_aperture_scanout_has_legal_VA0_branch':True,
        'this_legal_branch_observed_during_failed_sleep':False,
        'existing_64bit_wrappers_routed':False,
        'FB_write64_direct_edges':edges,
        'reservation_or_V71_retirement_deployable':False,
        'preferred_guard_shape':'Value substitution BEFORE original store, preserving exact typed ABI and original once; never restore-old-then-post-repair. Requires separate proof VA0 is reserved from legitimate consumers.',
        'manager_hook_minimum_prefixes':{'5':{'bytes':5,'rip_relative':False},'6':{'bytes':6,'rip_relative':False},'14':{'bytes':16,'rip_relative':True}},
        'manager_route_requirement':'Cannot use generic 14-byte Auto. Explicit short route requires current displacement check and separately reviewed Lilu failure/rollback behavior; failure may not be treated as unmodified entry without proof.',
        'hookcase_prefix_5_6_14_safe_stack_only':True,
        'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
        'machine_queries':[],'EFI_writes':[],'power_actions':[]}
(OUT/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'passed':True,'checks':len(checks),'native_legal_VA0_scanout_branch':True,'deployable':False,'power_actions':[]}))
