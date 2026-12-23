"""Offline-only audit of exact OpenCore checksum patch and native RTC bounds."""
from pathlib import Path
import hashlib,json,struct

p=Path(__file__).resolve().parent;root=p.parent
oc=root/'native-rtc-log-v1/export/ASUS-NativeRTC-v1-candidate/EFI/OC/OpenCore.efi'
b=oc.read_bytes();assert hashlib.sha256(b).hexdigest()=='aaffc69e9b06e897eb9c0d629b6a00cfde50fffd160896b539df1372e4f383ac'
# PE raw offsets equal RVA for these verified sections. Generic x64 patch:
# Comment, Base, Find, Replace, Mask, ReplaceMask; Size, Count, Skip, Limit.
desc=struct.unpack_from('<6Q4I',b,0x8e148)
assert desc==(0,0,0x76c65,0x76c6a,0x76c6f,0,5,4,0,0)
find=b[desc[2]:desc[2]+5];replacement=b[desc[3]:desc[3]+5];mask=b[desc[4]:desc[4]+5]
assert find.hex()=='be58000000' and replacement.hex()=='beffff0000' and mask.hex()=='fffeffffff'
assert b[0x47187:0x4718e]==bytes.fromhex('488d05ba6f0400')
assert b[0x4719a:0x4719f]==bytes.fromhex('e992e9ffff')
rtc=root/'capture-channel-audit/late-stage-20261031/AppleRTC-KC-view.macho';a=rtc.read_bytes()
sites=json.loads((p/'checksum-sites.json').read_text());assert len(sites)==4
for site in sites:
    at=int(site['file_offset'],16);native=a[at:at+5]
    assert all(x&m==y&m for x,y,m in zip(native,find,mask))
    assert native.hex()==site['native_bytes']
    # This is arithmetic matching the native pre-I/O bounds branch only.
    # It does not execute kext code, touch the hardware, or prove live bytes.
    patched_offset=int.from_bytes(replacement[1:],'little')
    assert patched_offset>>7==511 and patched_offset>>7>=2
phase_sites=[]
for at in range(0x1b20eaa,0x1b212ac-4):
    if a[at:at+5]==bytes.fromhex('beb7000000'):
        assert not all(x&m==y&m for x,y,m in zip(a[at:at+5],find,mask))
        phase_sites.append(hex(at+0xffffff8000100000))
assert phase_sites
result={'OpenCore_sha256':hashlib.sha256(b).hexdigest(),'descriptor_RVA':'0x8e148',
        'descriptor_fields':list(desc),'find':find.hex(),'replace':replacement.hex(),'mask':mask.hex(),
        'actual_OC_function_RVA':'0x4717a','generic_patcher_tailcall_RVA':'0x45b31',
        'four_native_checksum_sites':sites,'phase_B7_write_sites_not_matched':phase_sites,
        'expected_native_rejection':'offset 65535 -> bank511 >= native bank count2; reject before port IO',
        'conclusion':'Observed ffff error text is consistent with enabled existing DisableRtcChecksum protection; not independent evidence of RTC corruption.',
        'limitation':'Exact local binary/source compatibility, configuration and emitted text support attribution; no live patched-code attestation or per-error caller stack.',
        'upstream_reference':'https://github.com/acidanthera/OpenCorePkg/blob/master/Library/OcAppleKernelLib/CommonPatches.c#L2059-L2151',
        'physical_writes':[],'power_actions':[]}
(p/'checksum-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'four_sites_match':True,'native_rejects_before_IO':True,'B7_trace_write_not_targeted':True,'live_code_attested':False}))
