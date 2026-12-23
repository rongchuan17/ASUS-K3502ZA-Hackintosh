#!/usr/bin/env python3
import json,pathlib,plistlib,struct,sys
def visit(node):
 if isinstance(node,dict):
  if isinstance(node.get('asus-cursor-v10-linear-last'),bytes):yield node
  for value in node.values():
   if isinstance(value,(list,dict)):yield from visit(value)
 elif isinstance(node,list):
  for value in node:yield from visit(value)
def main():
 if len(sys.argv)!=3:sys.exit('Usage: decode-v10.py framebuffer.plist output.json')
 results=[]
 for n in visit(plistlib.loads(pathlib.Path(sys.argv[1]).read_bytes())):
  raw=n['asus-cursor-v10-linear-last']
  if len(raw)!=96:raise ValueError('Invalid v10 record')
  m=struct.unpack('<24I',raw)
  if m[0]!=10:raise ValueError('Invalid v10 version')
  fences=[]
  for reg,lo,hi in struct.iter_unpack('<III',n.get('asus-cursor-v10-fences',b'')):
   if not lo&1:continue
   fences.append(dict(register=hex(reg),lo=hex(lo),hi=hex(hi),start=hex(lo&0xfffff000),
    end_exclusive=hex((hi&0xfffff000)+4096),pitch=((hi&0x3ff)+1)*128,tiling='Y' if lo&2 else 'X'))
  d=dict(sequence=m[1],width=m[2],height=m[3],surface=m[4],slot=m[5],base=hex(m[6]),
   status=m[7],applied=m[7]==1,backing_mismatched_pixels=m[11],primary_pitch=m[15],
   matching_fence_index=m[8],fences=fences,
   status_meaning={1:'applied before native commit',2:'geometry/layout/state rejected',3:'fence geometry/tiling/stability rejected',
    4:'no unique overlapping fence',5:'PTE/descriptor validation rejected',6:'commit site not reached'}.get(m[7],'unknown'))
  results.append(d)
 pathlib.Path(sys.argv[2]).write_text(json.dumps(results,indent=2)+'\n')
 if not results:sys.exit('No v10 status records: verify loaded UUID, opt-in argument, route and sampled shape changes.')
 for d in results:print(json.dumps(d))
if __name__=='__main__':main()
