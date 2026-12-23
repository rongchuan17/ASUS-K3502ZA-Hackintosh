from pathlib import Path
import struct,json
here=Path(__file__).resolve().parent
def latest(key):return sorted(here.glob('*'+key+'.bin'))[-1].read_bytes()
def unpack(b,fmt,off):return struct.unpack_from('<'+fmt,b,off)
r=latest('ui-timeout-v1')[32:384]
g=latest('gpu-reset-v1')[32:416]
assert unpack(r,'I',0)==unpack(r,'I',348)==unpack(g,'I',0)==unpack(g,'I',376)==(1,)
o={'timeout_ms':(unpack(r,'Q',88)[0]-unpack(r,'Q',8)[0])/1e6,'valid_before_after':[unpack(r,'I',i)[0] for i in (56,136)],'context_valid_id_channel_ring':[unpack(r,'4I',i) for i in (280,320)],'active_elapsed':unpack(r,'Q',192)[0],'driver_reset_interval_ms':(unpack(g,'Q',48)[0]-unpack(g,'Q',40)[0])/1e6,'orphan_state_enabled_retired':unpack(latest('ccs-orphan-state'),'2I',8),'cross_wait_records':unpack(latest('cross-wait-v1'),'I',12)[0]}
print(json.dumps(o,indent=2))
