from pathlib import Path
import struct,json
p=Path(__file__).with_name('read-cache-strings.py');exec(p.read_text().split('for name,base in ')[0])
base=0x7ff8091ea000;header=read(base,32);n,sz=struct.unpack_from('<II',header,16);commands=read(base+32,sz);off=0;link=None;sym=None
for _ in range(n):
 cmd,size=struct.unpack_from('<II',commands,off)
 if cmd==0x19:
  seg=struct.unpack_from('<II16sQQQQIIII',commands,off)
  if seg[2].rstrip(b'\0')==b'__LINKEDIT':link=(seg[3],seg[5])
 if cmd==2:sym=struct.unpack_from('<6I',commands,off)
 off+=size
assert sym and link
_,_,symoff,count,stroff,strsize=sym;v=lambda offset:link[0]+offset-link[1]
raw=read(v(symoff),count*16);strings=read(v(stroff),strsize);symbols=[]
for i in range(count):
 idx,typ,sect,desc,val=struct.unpack_from('<IBBHQ',raw,i*16)
 if not idx or idx>=len(strings):continue
 end=strings.find(b'\0',idx);name=strings[idx:end].decode('utf-8','replace');symbols.append((val,name))
for target in [0x7ff80953db66,0x7ff80953e179,0x7ff8093a53ec]:
 near=sorted([(v,name) for v,name in symbols if v<=target],reverse=True)[:3];print(hex(target),[(hex(v),name) for v,name in near])
Path(__file__).with_name('SkyLight-symbols.json').write_text(json.dumps(symbols))
b=Path(__file__).with_name('SkyLight-analysis-only.macho').read_bytes();jt=0x7ff8093a551c
for i in range(8):
 rel=struct.unpack_from('<i',b,jt-base+4*i)[0];print('command',hex(0x80000070+i),'target',hex(jt+rel))
