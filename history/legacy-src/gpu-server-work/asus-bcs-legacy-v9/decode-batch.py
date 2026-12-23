#!/usr/bin/env python3
"""Decode bounded v8 snapshots; partial/unstable data is never treated as a valid payload."""
import json,struct,sys
from pathlib import Path
STATUS=['complete','object-read-failed','wrong-context','bad-history','not-target','bad-payload-range','partial-copy','metadata-changed','metadata-read-failed']
def packets(words):
    result=[];offset=0
    while offset<len(words):
        w=words[offset];client=(w>>29)&7;op=(w>>22)&127
        if w==0: name='MI_NOOP';length=1
        elif w==0x05000000:name='MI_BATCH_BUFFER_END';length=1
        elif client==2 and op in (0x42,0x53):
            name={0x42:'XY_FAST_COPY_BLT',0x53:'XY_SRC_COPY_BLT'}[op];length=(w&255)+2
        else:
            result.append({'offset_bytes':offset*4,'header':hex(w),'status':'unknown-header-stop'});break
        item={'offset_bytes':offset*4,'name':name,'declared_dwords':length}
        if offset+length>len(words):
            item['status']='truncated-packet';result.append(item);break
        raw=words[offset:offset+length];item['raw']=[hex(x) for x in raw]
        if client==2 and length==10:
            item.update(destination_address_raw=hex(raw[4]|raw[5]<<32),source_address_raw=hex(raw[8]|raw[9]<<32))
            if op==0x42:item.update(source_tiling=(raw[0]>>20)&3,destination_tiling=(raw[0]>>13)&3,color_depth=(raw[1]>>24)&7,destination_pitch=raw[1]&65535,source_pitch=raw[7]&65535)
        result.append(item);offset+=length
        if name=='MI_BATCH_BUFFER_END':
            item['trailing_dwords']=[hex(x) for x in words[offset:]];break
    return result

def decode(data):
    if len(data)!=376:raise ValueError('v8 buffer size mismatch')
    magic,version,capacity,n,record_size,max_words,_,_=struct.unpack_from('<8I',data)
    if (magic,version,capacity,record_size,max_words)!=(0x38424342,1,1,344,64):raise ValueError('v8 ABI mismatch')
    out={'reserved_count':n,'capacity':capacity,'records':[]}
    if not n:return out
    a=struct.unpack_from('<IIQ4IQ8IQII64I',data,32)
    begin,status,start,stamp,index,ctx,slot,gpu,count,copied,tbefore,tafter,nbefore,nafter,notify,stable,end_time,end,_=a[:19]
    committed=begin==end==1;expected=min(count,64)*4
    usable=committed and status==0 and bool(stable) and 2<=count<=4096 and copied==expected
    rec=dict(committed=committed,status=STATUS[status] if status<len(STATUS) else 'unknown',start_seconds=start/1e9,end_seconds=end_time/1e9,stamp=stamp,index=index,context_id=ctx,slot=slot,gpu_address=hex(gpu),declared_dwords=count,copied_bytes=copied,tail_before=hex(tbefore),tail_after=hex(tafter),next_before=nbefore,next_after=nafter,notify=bool(notify),metadata_stable=bool(stable),usable_prefix=usable,full_payload=usable and count<=64)
    rec['raw_copied_dwords']=[hex(x) for x in a[19:19+min(copied//4,64)]]
    rec['packets']=packets(list(a[19:19+copied//4])) if usable else []
    out['records'].append(rec);return out
if __name__=='__main__':print(json.dumps(decode(Path(sys.argv[1]).read_bytes()),indent=2))
