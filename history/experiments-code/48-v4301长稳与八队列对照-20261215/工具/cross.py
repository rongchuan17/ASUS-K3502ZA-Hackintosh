"""Decode only a completed, consistent Cross41 window. Output candidates, never a proof of task identity."""
import struct,sys,json
from pathlib import Path
def need(ok,key):
 if not ok:raise ValueError(key)
def decode(data):
 need(len(data)==2832,'length')
 magic,version,size,n=struct.unpack_from('<4I',data)
 need((magic,version,size)==(0x31574358,1,176),'version')
 out=[]
 indices=list(range(1,min(n,4)+1))+list(range(max(5,n-11),n+1))
 for i in indices:
  idx=i-1 if i<=4 else 4+(i-5)%12
  off=16+idx*176
  start,channel,epoch,seq=struct.unpack_from('<4I',data,off)
  endEpoch,nonNull,end,pad=struct.unpack_from('<4I',data,off+160)
  need(start==end==i and channel in (28,32) and nonNull in (0,1),'uncommitted')
  def snapshot(pos):
   when=struct.unpack_from('<Q',data,pos)[0]
   lanes={}
   for k,ch in enumerate([28,32]):
    valid,sent,done,waiting,work,peer,needed,returned=struct.unpack_from('<8I',data,pos+8+k*32)
    need(valid<=15 and waiting<=1 and work<=1,'bounds')
    gap=(sent-done)&0xffffffff
    state='unknown'
    if valid==15 and 0<gap<0x80000000 and waiting and 0<needed and peer<64 and peer!=ch:
     unresolved=(needed-returned)&0xffffffff
     if unresolved!=0x80000000:state='not_reached' if 0<unresolved<0x80000000 else 'reached'
    lanes[ch]=dict(valid=valid,sent=sent,done=done,wait=waiting,work=work,target=peer,needed=needed,returned=returned,state=state)
   matches=[]
   for ch,peer in [(28,32),(32,28)]:
    x,y=lanes[ch],lanes[peer]
    if x['state']!='not_reached' or x['target']!=peer or not y['valid']&1:continue
    ahead=(x['needed']-y['done'])&0xffffffff;gap=(y['sent']-y['done'])&0xffffffff
    if x['returned']==y['done'] and 0<ahead<=gap<0x80000000:matches.append([ch,peer,x['needed']])
   return dict(time=when,lanes=lanes,candidates=matches)
  b=snapshot(off+16);z=snapshot(off+88)
  comparable=epoch==endEpoch and 0<b['time']<=z['time']
  common=[]
  if comparable:
   for edge in b['candidates']:
    if edge in z['candidates'] and all((b['lanes'][q]['sent'],b['lanes'][q]['done'])==(z['lanes'][q]['sent'],z['lanes'][q]['done']) for q in (28,32)):common.append(edge)
  out.append(dict(number=i,seq=seq,channel=channel,epoch=epoch,after_epoch=endEpoch,returned_nonnull=bool(nonNull),before=b,after=z,stable_candidates=common))
 return out
if __name__=='__main__':print(json.dumps(decode(Path(sys.argv[1]).read_bytes()),indent=2))
