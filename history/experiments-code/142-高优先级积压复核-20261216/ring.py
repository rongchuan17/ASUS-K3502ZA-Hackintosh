import decode5,struct,sys
raw=open(sys.argv[1],'rb').read()
d=decode5.decode(raw)
assert len(d['rows'])==2048 and len(d['repeats'])==1024 and not d['excluded']
assert d['rows'][0]==[200000,(1<<38)-1024,3,63,15,63,1,1,1]
assert d['repeats'][-1]==[202047,(1<<38)+1023,3,63,0,1]
v=list(struct.unpack('<2051Q',raw))
def check():return decode5.decode(struct.pack('<2051Q',*v))
v[1+200000%2048]^=1<<21
assert check()['excluded']==1 and len(check()['repeats'])==1023
v[-2]+=3
assert len(check()['rows'])==2045
v[-1]+=60000000000
assert not check()['rows']
print('PASS 200000 concurrent records, 2048 wrap, stale slot, partial snapshot, expiry')
