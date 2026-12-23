#!/usr/bin/env python3
"""Decode saved observer bytes/plist, never reads live kernel memory."""
from pathlib import Path
import argparse,struct,json,plistlib,hashlib

def decode(b):
 if len(b)!=256:raise ValueError('expected 256 bytes')
 h=struct.unpack_from('<12I2Q',b)
 if h[:4]!=(0x314f5241,1,256,8):raise ValueError('header mismatch')
 if h[11] or h[13]:raise ValueError('reserved header not zero')
 if any(h[i] not in [0,1] for i in [8,9,10]):raise ValueError('invalid boolean')
 if h[9] and (not h[8] or not h[7]):raise ValueError('completion without claimed start')
 rows=[]
 for i in range(8):
  state,offset,value,reserved,receiver=struct.unpack_from('<4IQ',b,64+i*24)
  if state not in [0,1,2] or reserved:raise ValueError('invalid record state/reserved')
  if state==2 and (offset!=0xb0+i or value>255 or not receiver):raise ValueError('invalid completed record')
  rows.append({'state':state,'offset':hex(offset),'value':hex(value),'receiver':hex(receiver)})
 complete=all(r['state']==2 for r in rows)
 same=complete and len({r['receiver'] for r in rows})==1
 prefix_ok=h[5] in [6,8,10,12,13,14,16] and h[6] in [6,8,10,12,13,17]
 qualified=h[4]==3 and prefix_ok and h[8]==1 and h[9]==1 and h[10]==1 and h[12]==0 and complete and same
 raw=bytes(int(r['value'],16) for r in rows).hex() if complete else None
 return {'sha256':hashlib.sha256(b).hexdigest(),'hook_state':hex(h[4]),'copied_read':h[5],'copied_start':h[6],'start_calls':h[7],'claimed':h[8],'completed':h[9],'native_start_result':h[10],'active_receiver':hex(h[12]),'records':rows,'complete_eight':complete,'same_receiver':same,'qualification_checks_pass':qualified,'raw_first_returns':raw,'warning':'First native rtcSafeRead returns during first observed AppleRTC::start; not an atomic hardware snapshot, stack, sleep success, or proof of bank decode. Match boot and loaded UUID separately.'}

def from_plist(b):
 d=plistlib.loads(b);found=[]
 def visit(x):
  if isinstance(x,dict):
   if 'asus-rtc-start-observer-v1' in x:found.append(x['asus-rtc-start-observer-v1'])
   for k,v in x.items():
    if k=='IORegistryEntryChildren':visit(v)
  elif isinstance(x,list):
   for v in x:visit(v)
 visit(d)
 if len(found)!=1 or not isinstance(found[0],bytes):raise ValueError('need exactly one observer property')
 return found[0]
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('path');ap.add_argument('--plist',action='store_true');a=ap.parse_args();b=Path(a.path).read_bytes();print(json.dumps(decode(from_plist(b) if a.plist else b),indent=2))
