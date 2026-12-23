"""Fault injection of torn/corrupt/stale records, never a simulated hardware success."""
from journal import *
import json
case='e52d7dca-b85d-448e-aafc-edb5518223f9';boot='BE5812FC-E647-415D-B80A-1EB66173430D'
h=header(case,boot);r1=record(1,1);r2=record(2,3);good=h+r1+r2
assert len(decode(good,case,boot)['records'])==2
n=0
for cut in range(len(r2)):
 d=decode(h+r1+r2[:cut],case,boot);assert len(d['records'])==1;n+=1
for at in range(len(r2)):
 bad=bytearray(r2);bad[at]^=1;assert len(decode(h+r1+bad,case,boot)['records'])==1;n+=1
assert len(decode(h+r1+r1,case,boot)['records'])==1;n+=1
for c,b in [('00000000-0000-0000-0000-000000000000',boot),(case,'00000000-0000-0000-0000-000000000000')]:
 try:decode(good,c,b)
 except ValueError:pass
 else:raise AssertionError('stale identity accepted')
 n+=1
print(json.dumps({'fault_injections_passed':n,'prototype_only':True,'physical_backend':False,'retention_verified':False,'actual_fault_reconstructed':False}))
