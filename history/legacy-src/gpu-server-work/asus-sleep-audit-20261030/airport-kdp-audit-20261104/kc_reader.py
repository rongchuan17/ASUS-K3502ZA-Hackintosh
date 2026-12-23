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

