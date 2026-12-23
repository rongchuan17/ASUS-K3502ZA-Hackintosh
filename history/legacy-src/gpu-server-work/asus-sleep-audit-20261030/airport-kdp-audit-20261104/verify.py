"""Exact AirportItlwm legacy KDP inheritance, no execution of driver code."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib,json,struct,uuid
import kc_reader

OUT=Path(__file__).resolve().parent
AUDIT=OUT.parent
BINARY=AUDIT/'actual-gpu-power-route-20261102/current-baseline-content-20261102-150349/backup/EFI/OC/Kexts/AirportItlwm.kext/Contents/MacOS/AirportItlwm'
EXPECTED='AEF5621B-B1D8-3487-BC9D-92E035BC087E'
LOADED=AUDIT/'two-machine-debug-20261104/network-20261104-095428-883990/loaded.raw'
data=BINARY.read_bytes();assert struct.unpack_from('<I',data)[0]==0xfeedfacf
offset=32;symbols={};symrows=[];relocs={};table=None;ext=None;module_uuid=None
for _ in range(struct.unpack_from('<I',data,16)[0]):
    cmd,size=struct.unpack_from('<II',data,offset)
    if cmd==0x1b:module_uuid=str(uuid.UUID(bytes=data[offset+8:offset+24])).upper()
    if cmd==2:table=struct.unpack_from('<4I',data,offset+8)
    if cmd==0xb:ext=struct.unpack_from('<2I',data,offset+64)
    offset+=size
assert module_uuid==EXPECTED and table and ext
syms,count,strings,nbytes=table
for j in range(count):
    index,kind,section,desc,value=struct.unpack_from('<IBBHQ',data,syms+16*j)
    name=''
    if index:
        at=strings+index;end=data.index(b'\0',at,strings+nbytes);name=data[at:end].decode()
        symbols[name]=(value,kind)
    symrows.append(name)
for j in range(ext[1]):
    address,bits=struct.unpack_from('<iI',data,ext[0]+8*j)
    assert bits&(1<<27)
    if address>=0:relocs[address]={'name':symrows[bits&0xffffff], 'pcrel':bool(bits&(1<<24)),
                                  'length':(bits>>25)&3,'type':bits>>28}
legacy=[(0x9e8,'__ZN19IONetworkController6enableEP16IOKernelDebugger'),
        (0x9f0,'__ZN19IONetworkController7disableEP16IOKernelDebugger'),
        (0x9f8,'__ZN19IONetworkController20attachDebuggerClientEPP16IOKernelDebugger'),
        (0xa00,'__ZN19IONetworkController20detachDebuggerClientEP16IOKernelDebugger'),
        (0xa08,'__ZN19IONetworkController13receivePacketEPvPjj'),
        (0xa10,'__ZN19IONetworkController10sendPacketEPvj'),
        (0xa18,'__ZN19IONetworkController21getDebuggerLinkStatusEv'),
        (0xa20,'__ZN19IONetworkController15setDebuggerModeEb')]
vtable=symbols['__ZTV12AirportItlwm'][0];rows=[]
for slot,name in legacy:
    address=vtable+16+slot;entry=relocs[address]
    assert entry=={'name':name,'pcrel':False,'length':3,'type':0}
    assert symbols[name][0]==0
    rows.append({'vptr_slot':hex(slot),'relocation_address':hex(address),'inherited_import':name})
assert len([l for l in LOADED.read_text().splitlines() if 'com.zxystd.AirportItlwm (' in l and EXPECTED in l])==1

kc_reader.EXPECTED['com.apple.iokit.IO80211Family']='4184F404-9547-3499-A311-C1920829EA25'
boot=kc_reader.Collection(kc_reader.BOOT)
native=boot.image('com.apple.iokit.IO80211Family');net=boot.image('com.apple.iokit.IONetworkingFamily')
assert len([l for l in LOADED.read_text().splitlines() if native.name+' (' in l and native.uuid in l])==1
native_rows=[]
for slot,name in legacy:
    row=native.slot('__ZTV17IO80211Controller',slot)
    assert int(row['target'],16)==net.symbols[name]
    native_rows.append({**row,'inherited_symbol':name})
placeholder=[]
for name in [legacy[4][1],legacy[5][1]]:
    va=net.symbols[name];raw=net.read(va,26)
    assert raw[:4].hex()=='554889e5' and raw[4:7].hex()=='488d3d' and raw[11:14].hex()=='488d35'
    assert raw[18:22].hex()=='31c05de9'
    target=va+26+struct.unpack('<i',raw[22:26])[0]
    assert target==0xffffff8000a86b60
    placeholder.append({'symbol':name,'VA':hex(va),'bytes':raw.hex(),'only_tailcall':'IOLog','target':hex(target)})
kernel_symbols=(AUDIT/'worker-pm-audit-20261031/kernel-kc-symbols.txt').read_text()
assert 'ffffff8000a86b60 (__TEXT,__text) external _IOLog' in kernel_symbols

interesting=lambda s:any(t in s.lower() for t in ['kdppoller','networkpacketpoller','kdp_register','sendpacket','receivepacket'])
airport_defined=[s for s,(v,k) in symbols.items() if v and (k&0x0e)!=0 and interesting(s)]
native_defined=[s for s,v in native.symbols.items() if v and interesting(s)]
assert not airport_defined and not native_defined
result={'recorded_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'passed':True,
        'scope':'Offline exact binary/relocations/KC inheritance; no live vtable reads',
        'AirportItlwm_UUID':module_uuid,'AirportItlwm_binary':str(BINARY),'AirportItlwm_sha256':hashlib.sha256(data).hexdigest(),
        'UUID_matches_saved_live_loaded_list':True,'loaded_evidence':str(LOADED),
        'Airport_legacy_vtable_inherited_slots':rows,'IO80211Family_UUID':native.uuid,
        'BootKC_path':str(boot.path),'BootKC_sha256':boot.sha,'IO80211Controller_inherited_slots':native_rows,
        'legacy_send_receive_placeholders':placeholder,
        'Airport_defined_named_KDP_or_hardware_debugger_callbacks':airport_defined,
        'IO80211Family_defined_named_KDP_or_hardware_debugger_callbacks':native_defined,
        'legacy_wifi_hardware_KDP_callbacks_implemented':False,
        'new_Skywalk_concrete_backend_found':False,'new_Skywalk_global_absence_proven':False,
        'KDP_transport_qualified':False,
        'limits':['Static relocation/chained-pointer evidence, not live-vtable readback.',
                  'Private laobamac AirportItlwm2.4 fork; upstream source is not claimed byte-identical.',
                  'Generic packet receive and input polling APIs are not debugger polling qualification.',
                  'No Skywalk concrete driver-owned polled TX/RX implementation found in these two images; all possible framework/dynamic providers are not excluded.',
                  'No WiFi link, driver, debug args, EFI, network configuration or power state changed.'],
        'EFI_writes':[],'network_changes':[],'power_actions':[]}
(OUT/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'passed':True,'Airport_inherited_KDP_slots':len(rows),'native_parent_inherited_slots':len(native_rows),'wifi_KDP_qualified':False}))
