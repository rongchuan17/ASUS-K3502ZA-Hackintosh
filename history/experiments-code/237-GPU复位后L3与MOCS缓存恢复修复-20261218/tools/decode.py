"""Decode complete GPR1 records. Output no kernel pointers."""
import json,struct,sys
from pathlib import Path
def decode(b):
    if len(b)!=3104:raise ValueError('GPR1 length')
    magic,ver,cap,n,size=struct.unpack_from('<5I',b)
    if (magic,ver,cap,size)!=(0x31525047,1,8,384):raise ValueError('GPR1 header')
    for j in range(min(8,n)):
        off=32+384*j
        start,own,sib,flags,did=struct.unpack_from('<5I',b,off)
        end,pad=struct.unpack_from('<II',b,off+376)
        if start!=j+1 or end!=start:continue
        row=dict(slot=j+1,own=own,sib=sib,flags=flags&127,did=did)
        if own==0 and sib==1 and flags>>28==10:
            fields='stamp_bit equals_sent sent_pending item_pending queued_type2 work bound wait empty head_ne_tail nonzero_tail tail_matches_item retire_in_range stable_before_replay stable_after_replay'.split()
            row.update(index=24+((flags>>7)&7),item_stamp=pad)
            row.update({k:bool(flags&(1<<i)) for i,k in enumerate(fields,10)})
            valid=row['stable_before_replay'] and row['stable_after_replay']
            for i,k in enumerate(['post_head_tail_zero','post_stamps_same','post_queued_type2'],25):
                row[k]=bool(flags&(1<<i)) if valid else None
        else:
            row['order_stage']=pad
        yield row
if __name__=='__main__':
    for name in sys.argv[1:]:
        for row in decode(Path(name).read_bytes()):print(json.dumps(row))
