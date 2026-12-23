"""Exact saved/current KC vtable audit. Never executes target driver code."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib,json,re,struct,uuid

OUT=Path(__file__).resolve().parent
BOOT=Path('/System/Library/KernelCollections/BootKernelExtensions.kc')
SYSTEM=Path('/System/Library/KernelCollections/SystemKernelExtensions.kc')
CACHE0=0xffffff8000100000
EXPECTED={
 'com.apple.iokit.IONetworkingFamily':'0E40B82F-4995-3F34-9955-EC28B68057A2',
 'com.apple.iokit.IOSkywalkFamily':'A6EDB8DB-175B-3A49-8919-5769FCDB6BED',
 'com.apple.iokit.IOUserEthernet':'BFA03CEA-7396-3B9E-9D48-75E792B38373',
}

class Collection:
 def __init__(self,path):
  self.path=path;self.data=path.read_bytes();self.sha=hashlib.sha256(self.data).hexdigest();self.entries={};self.fixups=None;self.topsegs=[];self.header_va=None
  b=self.data;o=32
  assert struct.unpack_from('<I',b)[0]==0xfeedfacf
  for _ in range(struct.unpack_from('<I',b,16)[0]):
   c,n=struct.unpack_from('<II',b,o);assert n>=8
   if c==0x80000035:
    va,fo,si=struct.unpack_from('<QQI',b,o+8);name=b[o+si:b.index(b'\0',o+si,o+n)].decode();self.entries[name]=(va,fo)
   if c==0x80000034:self.fixups=struct.unpack_from('<II',b,o+8)
   if c==0x19:
    seg=struct.unpack_from('<4Q',b,o+24);self.topsegs.append(seg)
    if b[o+8:o+24].split(b'\0')[0]==b'__TEXT':self.header_va=seg[0]
   o+=n
 def image(self,name):return Image(self,name)
 def is_chained_pointer(self,offset,fixups=None,header_va=None,segments=None):
  b=self.data;fo,length=fixups or self.fixups;h=struct.unpack_from('<7I',b,fo);assert h[0]==0
  header_va=self.header_va if header_va is None else header_va
  segments=self.topsegs if segments is None else segments
  # segment_offset is relative to the collection's preferred Mach header VM,
  # not necessarily its file offset. BootKC __HIB makes the two diverge.
  vas=[vm+offset-fileoff for vm,size,fileoff,filesize in segments if fileoff<=offset and offset+8<=fileoff+filesize]
  assert len(vas)==1 and header_va is not None
  relative=(vas[0]-header_va)&0xffffffffffffffff
  def file_at(rel):
   va=(header_va+rel)&0xffffffffffffffff
   offsets=[fileoff+va-vm for vm,size,fileoff,filesize in segments if vm<=va and va+8<=vm+filesize]
   assert len(offsets)==1
   return offsets[0]
  st=fo+h[1];count=struct.unpack_from('<I',b,st)[0]
  for i in range(count):
   rel=struct.unpack_from('<I',b,st+4+4*i)[0]
   if not rel:continue
   x=st+rel;size,pg,fmt,seg,maximum,npages=struct.unpack_from('<IHHQIH',b,x)
   if not seg<=relative<seg+pg*npages:continue
   assert fmt==11 and pg==4096 and size>=22+2*npages
   pi=(relative-seg)//pg;start=struct.unpack_from('<H',b,x+22+2*pi)[0]
   if start==0xffff:return False
   assert not start&0x8000
   at=seg+pi*pg+start;end=seg+(pi+1)*pg;seen=set()
   while True:
    assert at+8<=end and at not in seen;seen.add(at)
    if at==relative:return True
    raw=struct.unpack_from('<Q',b,file_at(at))[0];step=(raw>>51)&0xfff
    if not step:return False
    at+=step
  return False

class Image:
 def __init__(self,kc,name):
  self.kc=kc;self.name=name;self.va,self.fo=kc.entries[name];b=kc.data;o=self.fo+32;self.segs=[];table=None;self.uuid=None;self.symbols={};self.fixups=None
  for _ in range(struct.unpack_from('<I',b,self.fo+16)[0]):
   c,n=struct.unpack_from('<II',b,o)
   if c==0x19:self.segs.append(struct.unpack_from('<4Q',b,o+24))
   if c==0x1b:self.uuid=str(uuid.UUID(bytes=b[o+8:o+24])).upper()
   if c==2:table=struct.unpack_from('<4I',b,o+8)
   if c==0x80000034:self.fixups=struct.unpack_from('<II',b,o+8)
   o+=n
  assert self.uuid==EXPECTED[name] and table
  syms,count,strings,stringbytes=table
  for i in range(count):
   index,kind,section,desc,value=struct.unpack_from('<IBBHQ',b,syms+16*i)
   if index:
    start=strings+index;end=b.index(b'\0',start,strings+stringbytes);self.symbols[b[start:end].decode()]=value
 def offset(self,va,n):
  offsets=[fo+va-vm for vm,size,fo,length in self.segs if vm<=va and va+n<=vm+length];assert len(offsets)==1;return offsets[0]
 def read(self,va,n):
  off=self.offset(va,n);return self.kc.data[off:off+n]
 def slot(self,table,slot):
  va=self.symbols[table]+16+slot;off=self.offset(va,8)
  chained=self.kc.is_chained_pointer(off,self.fixups,self.va,self.segs) if self.fixups else self.kc.is_chained_pointer(off)
  assert chained,(self.name,table,hex(slot),hex(off))
  raw=struct.unpack('<Q',self.read(va,8))[0]
  assert raw>>63==0 and ((raw>>30)&3)==0
  target=CACHE0+(raw&0x3fffffff)
  return {'vptr_slot':hex(slot),'symbol_table_plus16_applied':True,'VA':hex(va),'file_offset':hex(off),'raw':hex(raw),'cache_level':0,'target':hex(target)}

boot=Collection(BOOT);system=Collection(SYSTEM)
net=boot.image('com.apple.iokit.IONetworkingFamily');sky=boot.image('com.apple.iokit.IOSkywalkFamily');user=system.image('com.apple.iokit.IOUserEthernet')
loaded=(OUT.parent/'network-20261104-093143/loaded.raw').read_text()
for image in [net,sky,user]:assert len([l for l in loaded.splitlines() if image.name+' (' in l and image.uuid in l])==1
methods=[('__ZN19IONetworkController20attachDebuggerClientEPP16IOKernelDebugger',0x9f8),('__ZN19IONetworkController13receivePacketEPvPjj',0xa08),('__ZN19IONetworkController10sendPacketEPvj',0xa10)]
tables=[(net,'__ZTV19IONetworkController'),(net,'__ZTV20IOEthernetController'),(sky,'__ZTV23IOSkywalkLegacyEthernet'),(user,'__ZTV24IOUserEthernetController')]
rows=[]
for symbol,slot in methods:
 target=net.symbols[symbol]
 for image,table in tables:
  row=image.slot(table,slot);row.update(table=table,bundle=image.name,expected_symbol=symbol,expected_target=hex(target));assert int(row['target'],16)==target;rows.append(row)
# Both actual inherited poll methods are tiny logger placeholders, not hardware IO.
logger=0xffffff8000a86b60
for symbol in [methods[1][0],methods[2][0]]:
 va=net.symbols[symbol];raw=net.read(va,26)
 assert raw[:4].hex()=='554889e5' and raw[4:7].hex()=='488d3d' and raw[11:14].hex()=='488d35'
 assert raw[18:22].hex()=='31c05de9'
 target=va+26+struct.unpack('<i',raw[22:26])[0];assert target==logger
kernel_symbols=(OUT.parents[1]/'worker-pm-audit-20261031/kernel-kc-symbols.txt').read_text();assert f'{logger:016x} (__TEXT,__text) external _IOLog' in kernel_symbols
pure_virtual=0xffffff8000bb59c0
assert f'{pure_virtual:016x}' in kernel_symbols and '___cxa_pure_virtual' in kernel_symbols
poller_rows=[]
for slot in [0x118,0x120,0x138,0x140,0x148]:
 row=sky.slot('__ZTV25IOSkywalkNetworkKDPPoller',slot);assert int(row['target'],16)==pure_virtual;poller_rows.append(row)
required=['__ZN25IOSkywalkNetworkKDPPoller5startEP25IOSkywalkNetworkInterfaceb','__ZN25IOSkywalkNetworkKDPPoller13handleRequestENS_11RequestTypeE','__ZN25IOSkywalkNetworkKDPPoller11poller_sendEPvj','__ZN25IOSkywalkNetworkKDPPoller14poller_receiveEPvPjj']
assert all(sky.symbols.get(s) for s in required)
assert '_kdp_register_send_receive' in sky.symbols and '_kdp_register_link' in sky.symbols
result={'captured_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'read_only_analysis':True,'collections':[{'path':str(k.path),'sha256':k.sha} for k in [boot,system]],'images':[{'bundle':i.name,'UUID':i.uuid,'UUID_matches_archived_current_boot_loaded_list':True,'file_offset':hex(i.fo),'preferred_VA':hex(i.va)} for i in [net,sky,user]],'vtable_resolution':'Exact chained-format11 membership, cache0 target decode from same KC kernel symbol base, vptr is table+16','legacy_slots':rows,'legacy_send_receive_only_tailcall_IOLog':True,'logger_target':hex(logger),'IOSkywalk_independent_KDP_framework_present':True,'framework_required_symbols':{s:hex(sky.symbols[s]) for s in required},'abstract_poller_pure_virtual_slots':poller_rows,'abstract_target':hex(pure_virtual),'IOUserEthernet_KDP_named_symbols':[s for s in user.symbols if 'KDP' in s],'current_device_concrete_poller_backend_found':False,'current_device_concrete_poller_backend_absence_proven_globally':False,'KDP_transport_qualified':False,'limits':['This audits exact local KC images matching loaded UUIDs, not live-vtable bytes or same-boot code readback.','Legacy placeholder inheritance does not exclude the separately present IOSkywalk KDP framework.','The independent framework requires concrete driver implementations; current AppleUserECM concrete subclass/owner binding is not found or qualified here.','No global live callback pointer or every loaded image was scanned; no universal hardware-unsupported conclusion.','No KDP connect, panic, sleep, debug-arg or network change was performed.'],'EFI_writes':[],'power_actions':[],'network_changes':[]}
(OUT/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'legacy_slot_checks':len(rows),'abstract_poller_slots':len(poller_rows),'framework_exists':True,'device_backend_qualified':False,'power_actions':[]}))
