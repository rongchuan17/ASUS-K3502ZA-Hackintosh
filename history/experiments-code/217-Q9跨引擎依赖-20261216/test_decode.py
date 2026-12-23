from q9 import *
def bad(f):
 try:f()
 except ValueError:return
 raise AssertionError('accepted invalid input')
fix=Path('fixture.bin').read_bytes()
ev=merge([(fix,fix)]);assert len(ev)==13
edge,=edges(ev);s,p,w,t=edge
assert (s.engine,s.ch,p.arg,w.arg,w.value,t.engine)==(0,1,7,27,500,1)
assert len(batches(ev))==1
assert not list(edges(ev+[p._replace(seq=0)]))
assert not list(edges(ev+[s._replace(begin=s.begin-1,seq=14,ch=3)]))
assert not list(edges([v if v!=w else v._replace(end=s.end) for v in ev]))
assert not list(edges([v if v!=w else v._replace(engine=2) for v in ev]))
assert list(edges(ev+[t._replace(seq=14)]))[0][-1] is None
assert list(edges([v if v!=w else v._replace(value=501) for v in ev]))[0][-1] is None
def mutate(blob,pos,fmt,v):
 out=bytearray(blob);struct.pack_into('<'+fmt,out,pos,v);return bytes(out)
for x in (fix[1:],fix+b'0',mutate(fix,0,'I',0),mutate(fix,16,'Q',1<<63)):bad(lambda:header(x))
for pos,fmt,v in [(8,'Q',0),(16,'I',0xffffffff),(20,'I',0),(20,'I',0x01000301),(24,'I',255)]:
 x=mutate(fix,32+pos,fmt,v);bad(lambda:pair(x,x))
for off in range(0,32):
 n=32*7+off
 corrupt=mutate(fix,n,'B',fix[n]^128)
 assert 7 not in pair(fix,corrupt)
 bad(lambda:merge([(fix,corrupt)]))
 assert merge([(fix,corrupt),(fix,fix)])==ev
bad(lambda:pair(fix,mutate(fix,24,'Q',1)))
bad(lambda:pair(fix,mutate(fix,16,'Q',12)))
bad(lambda:pair(fix,mutate(fix,16,'Q',13+N)))
def synthetic(n):
 raw=bytearray(262176);H.pack_into(raw,0,0x39514558,1,N,32,n,0)
 for i in range(n-N+1,n+1):R.pack_into(raw,32+((i-1)%N)*32,i,i*100,10,1,27,i%2**32)
 return bytes(raw)
n=2**32-17;aa,bb,cc=[synthetic(n+s) for s in (0,25,500)]
r=merge([(aa,bb),(bb,cc)])
assert len(r)==N and r[0].seq==n+25-N+1 and r[-1].seq==n+25
bad(lambda:merge([(aa,bb),(cc,mutate(cc,24,'Q',5))]))
print('PASS nested calls, incomplete and ambiguous matches, malformed ABI, 32 torn bytes, circular overlap across 2^32')
