from pathlib import Path
import struct
p=Path(__file__).with_name('read-cache-strings.py');exec(p.read_text().split('for name,base in ')[0])
base=0x7ff8091EA000;raw=read(base,32);hdr=list(struct.unpack('<8I',raw));cmds=read(base+32,hdr[5]);off=0
while off<len(cmds):
 cmd,sz=struct.unpack_from('<II',cmds,off)
 if cmd==0x19:
  seg=list(struct.unpack_from('<II16sQQQQIIII',cmds,off))
  if seg[2].rstrip(b'\0')==b'__TEXT':
   data=bytearray(read(base,seg[4]));sections=[]
   for i in range(seg[-2]):
    a=list(struct.unpack_from('<16s16sQQIIIIIIII',cmds,off+72+80*i));a[4]=a[2]-base;a[6]=0;a[7]=0;sections.append(struct.pack('<16s16sQQIIIIIIII',*a))
   seg[5]=0;seg[6]=len(data);segment=struct.pack('<II16sQQQQIIII',*seg)+b''.join(sections);hdr[3]=1;hdr[4]=1;hdr[5]=len(segment);hdr[6]=0;data[:32]=struct.pack('<8I',*hdr);data[32:32+len(segment)]=segment
   Path(__file__).with_name('SkyLight-analysis-only.macho').write_bytes(data)
   target=0x7ff8096ca472
   for j in range(len(data)-7):
    if data[j] in [0x48,0x4c] and data[j+1]==0x8d and (data[j+2]&0xc7)==5 and base+j+7+struct.unpack_from('<i',data,j+3)[0]==target:print('init-string-xref',hex(base+j))
   break
 off+=sz
