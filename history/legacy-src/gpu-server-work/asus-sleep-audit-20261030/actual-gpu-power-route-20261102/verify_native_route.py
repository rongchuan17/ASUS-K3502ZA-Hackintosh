"""Offline native call-edge verification. No loading, patching, or power actions."""
from pathlib import Path
import struct,json,uuid,hashlib,datetime
ROOT=Path(__file__).resolve().parent;AUDIT=ROOT.parent
class Mach:
    def __init__(self,path):
        self.path=Path(path);self.data=self.path.read_bytes();self.segments=[];self.uuid=None;o=32
        assert struct.unpack_from('<I',self.data,0)[0]==0xfeedfacf
        for _ in range(struct.unpack_from('<I',self.data,16)[0]):
            c,n=struct.unpack_from('<II',self.data,o);assert n>=8
            if c==0x19:self.segments.append(struct.unpack_from('<QQQQ',self.data,o+24))
            if c==0x1b:self.uuid=str(uuid.UUID(bytes=self.data[o+8:o+24])).upper()
            o+=n
    def bytes(self,va,n):
        match=[fo+va-vm for vm,vs,fo,fs in self.segments if vm<=va and va+n<=vm+fs];assert len(match)==1
        return self.data[match[0]:match[0]+n]
    def ptr(self,va):return struct.unpack('<Q',self.bytes(va,8))[0]
    def call(self,va):
        raw=self.bytes(va,5);assert raw[0]==0xe8;return va+5+struct.unpack('<i',raw[1:])[0]
    def signature(self,va,hexbytes):assert self.bytes(va,len(bytes.fromhex(hexbytes)))==bytes.fromhex(hexbytes)
tgl=Mach(AUDIT.parent/'asus-upgrade-20261029/backup/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')
acc=Mach(AUDIT/'worker-pm-audit-20261031/IOAcceleratorFamily2-ANALYSIS-ONLY-KC-view.macho')
graphics=Mach(AUDIT/'worker-pm-audit-20261031/IOGraphicsFamily-ANALYSIS-ONLY.macho')
kernel=Mach(AUDIT/'capture-channel-audit/late-stage-20261031/kernel-KC-view.macho')
assert tgl.uuid=='BA3AA1C0-FE6B-33B3-9D85-73F848394E3D'
assert acc.uuid=='6C4A16B1-66DC-3A8B-9F0B-D3E027B16EB1'
assert graphics.uuid=='74AA6483-8AB4-3A94-8143-5E306C16D7DA'
assert kernel.uuid=='1291D44A-C0CD-3AC7-A9E4-CA2749B33959'
# IOFBController explicitly sends WillSleep(3) with nonzero argument.
graphics.signature(0x14cef291,'ba010000004c89ffbe03000000')
assert graphics.call(0x14cef29e)==0x14cee230
# Exact signed jump table selects the system-sleep handler arm for event 3.
table=0x14baea40
assert table+struct.unpack('<i',acc.bytes(table+8,4))[0]==0x14bae835
acc.signature(0x14bae85a,'31d248837dc8000f95c2be03000000')
assert acc.call(0x14bae869)==0x14ba6144
acc.signature(0x14ba61cf,'ff90d8090000')
assert tgl.ptr(0xd1060+16+0x9d8)==0x28916
tgl.signature(0x2893a,'ff9018010000')
assert tgl.ptr(0xd3940+16+0x118)==0x3913c
assert tgl.ptr(0xd73f0+0x128)==0x56844
tgl.signature(0x39140,'488d05a9e209005dffa028010000')
# The scheduler's +448 object is created as an IOTimerEventSource.
tgl.signature(0x5654d,'49898548040000')
init_reloc=(AUDIT/'worker-pm-audit-20261031/tgl-relocations.txt').read_text()
assert '__ZN18IOTimerEventSource16timerEventSourceEP8OSObjectPFvS1_PS_E' in init_reloc
tgl.signature(0x56863,'ff9018020000');tgl.signature(0x56873,'ff9058010000')
assert kernel.ptr(0xffffff80002680b0+16+0x218)==0xffffff8000acfe00
assert kernel.ptr(0xffffff80002680b0+16+0x158)==0xffffff8000acfab0
symbols=(AUDIT/'worker-pm-audit-20261031/kernel-kc-symbols.txt').read_text()
assert 'ffffff8000acfe00 (__TEXT,__text) external __ZN18IOTimerEventSource13cancelTimeoutEv' in symbols
assert 'ffffff8000acfab0 (__TEXT,__text) external __ZN18IOTimerEventSource7disableEv' in symbols
# The RCS candidate classifies a separate, specific native state-0 caller.
assert tgl.call(0x2aa6a)==0x267ac
fragment=AUDIT/'worker-sleep-contract-v2/fragments/v71EmrEnforcer.cpp'
text=fragment.read_text();source=AUDIT/'fb-timing-divguard-v1/project/src/NootedGreen/kern_gen11.cpp'
assert text.strip() in source.read_text()
assert text.index('readReg32')<text.index('mmioValid')
assert 'thread_call_enter_delayed' in text
power=Path((ROOT/'latest-same-boot-power.txt').read_text().strip());p=json.loads((power/'summary.json').read_text())
startup=json.loads((ROOT/'startup-qualification.json').read_text());assert p['boot_uuid']==startup['boot_uuid']
accelerator=[x for x in p['gpu'] if x['class']=='IntelAccelerator'];assert len(accelerator)==1 and not accelerator[0]['power_plane_member']
result={'verified_local':datetime.datetime.now().astimezone().isoformat(),'pass':True,
 'identities':{str(m.path):m.uuid for m in [tgl,acc,graphics,kernel]},
 'same_boot_uuid':p['boot_uuid'],'native_edges':[ 'IOFBController WillSleep(3,arg=1)',
 'IOAccelDisplayPipe event3 -> IOGraphicsAccelerator2::system_will_sleep',
 'accelerator virtual9D8 -> IntelAccelerator::systemWillSleep',
 'scheduler virtual118 -> IGScheduler5::systemWillSleep -> IGScheduler::systemWillSleep',
 'scheduler timer448 -> cancelTimeout and disable'],
 'separate_candidate_call':'setPowerState0+0xB4 (RVA2AA6A) -> stopGraphicsEngine; returnRVA2AA6F',
 'native_timer_cancellation_implies_custom_workers_drained':False,
 'v71_has_separate_delayed_rearm':True,'live_accelerator_power_plane_member':False,
 'failed_sleep_execution_observed':False,'hardware_fault_cause_identified':False,
 'startup_divide_guard_qualified':startup['startup_code_qualified'],
 'sleep_success_verified':False,'physical_writes':[],'power_actions':[]}
(ROOT/'native-route-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(result,ensure_ascii=False,indent=2))
