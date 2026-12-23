from guard import *
d=numbers(next(root.glob('56-*/证据/pre')).read_text())
assert not health(d,'rcs1') and len(observations(d))==1
assert health(numbers(next(root.glob('58-*/现场/counters')).read_text()),'rcs1')
for name in 'count stable confirmed active expired moved pointer'.split():d['bcs5-'+name]=int(name in ('count','stable','confirmed'))
assert not health(d,'bcs5') and len(observations(d))==2
d['csb-invalid-bank-guards']=1
assert health(d,'bcs5')==['csb-invalid-bank-guards=1']
del d['csb-invalid-bank-guards']
assert health(d,'bcs5')==['missing csb-invalid-bank-guards']
print('PASS')
