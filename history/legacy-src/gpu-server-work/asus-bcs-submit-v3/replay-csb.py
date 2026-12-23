"""按精确原生反汇编离线复算CSB转换；不访问设备、不修改系统。"""
import struct,json,sys
from pathlib import Path

def convert(lo,hi):
    mask=0x3ff8000
    outgoing=lo&mask; incoming=hi&mask; delta=lo^hi
    value=int(incoming==mask and outgoing!=mask)
    value|=8 if outgoing==mask and incoming!=mask and not(lo&1) else 0
    value|=0x8000 if incoming!=mask and delta<0x8000 else 0
    value|=4 if incoming!=mask and delta>=0x8000 and outgoing!=mask and not(lo&1) else 0
    reason=hi&15
    value|=2 if reason==5 or (incoming!=mask and lo&1) else 0
    value|=16 if reason==0 and incoming!=mask else 0
    value|={1:32,2:64,4:128,3:256}.get(reason,0)
    value|=(lo&4)<<9
    word=(((lo&~7)<<26)|((lo<<10)&0x3f0000)|((hi>>3)&0x1f800000)|((hi>>10)&0xffe0)|((hi>>12)&7))&0xffffffff
    return value,word

def main(path):
    data=Path(path).read_bytes();h=struct.unpack_from('<8I',data);records=[]
    for i in range(min(h[2],h[3])):
        r=struct.unpack_from('<IIQ6I',data,32+40*i)
        if r[0]==r[7]==i+1:records.append(r)
    count=0;fail=[]
    for a,b in zip(records,records[1:]):
        if a[1]==70 and b[1]==71 and a[4]==b[4]:
            expected=convert(a[5],a[6]);actual=(b[5],b[6]);count+=1
            if expected!=actual:fail.append({'slot':a[0],'expected':expected,'actual':actual})
    result={'paired_records':count,'mismatches':fail,'success':count>0 and not fail}
    print(json.dumps(result,indent=2));return 0 if result['success'] else 1

if __name__=='__main__':sys.exit(main(sys.argv[1]))
