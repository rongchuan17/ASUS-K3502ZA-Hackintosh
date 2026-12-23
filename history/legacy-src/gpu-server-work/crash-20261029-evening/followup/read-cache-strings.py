from pathlib import Path
import struct,re,json
root=Path('/System/Volumes/Preboot/Cryptexes/OS/System/Library/dyld');maps=[]
for f in root.glob('dyld_shared_cache_x86_64h*'):
 if f.suffix in ['.atlas','.map']:continue
 with f.open('rb') as h:
  head=h.read(32);off,n=struct.unpack_from('<II',head,16);h.seek(off)
  for i in range(n):
   a,size,offset,mp,ip=struct.unpack('<QQQII',h.read(32));maps.append((a,a+size,offset,f))
def read(a,n):
 for lo,hi,off,f in maps:
  if lo<=a and a+n<=hi:
   with f.open('rb') as h:h.seek(off+a-lo);return h.read(n)
 raise ValueError(hex(a))
for name,base in [('SkyLight',0x7FF8091EA000),('AppleGVACore',0x7FFA0C23F000)]:
 head=read(base,32);magic,cpu,sub,filetype,ncmds,sz,flags,res=struct.unpack('<8I',head);assert magic==0xfeedfacf
 cmds=read(base+32,sz);off=0;print(name)
 for _ in range(ncmds):
  cmd,size=struct.unpack_from('<II',cmds,off)
  if cmd==0x19:
   seg=struct.unpack_from('<II16sQQQQIIII',cmds,off);nsec=seg[-2]
   for i in range(nsec):
    p=off+72+i*80;section=struct.unpack_from('<16s16sQQIIIIIIII',cmds,p);sn=section[0].split(b'\0')[0]
    if sn==b'__cstring':
     data=read(section[2],section[3]);Path(__file__).with_name(name+'-cstring.txt').write_text(data.replace(b'\0',b'\n').decode('utf-8','replace'))
     for m in re.finditer(rb'[^\0]+',data):
      if len(m.group())<200 and re.search(rb'GVA|gva',m.group()):print(hex(section[2]+m.start()),m.group().decode('utf-8','replace'))
    if sn==b'__cfstring':
     data=read(section[2],section[3]);entries=[]
     for q in range(0,len(data)-31,32):
      isa,flags,ptr,ln=struct.unpack_from('<QQQQ',data,q);ptr = 0x7ff800000000 + (ptr & 0x3ffffffff)
      if not 0<ln<500:continue
      try:text=read(ptr,ln).decode('utf-8','replace')
      except ValueError:continue
      entries.append({'object':hex(section[2]+q),'text':text,'flags':flags})
      if re.search(r'(?i)gva|yuv|pixel|composit|video|nv12|software|hardware',text):print('CF',hex(section[2]+q),repr(text))
     Path(__file__).with_name(name+'-cfstrings.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2))
  off+=size
