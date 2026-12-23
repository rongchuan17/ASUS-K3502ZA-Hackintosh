import sys,json
from pathlib import Path
sys.path.insert(0,'tools')
from decode import decode
for i in range(2):
    for j in range(4):
        b=Path(f'tmp/synthetic-{i}-{j}.bin').read_bytes()
        r,=decode(b)
        assert (r['index'],r['item_stamp'],r['flags'])==(31,677,45)
        assert all(r[k] for k in 'stamp_bit equals_sent sent_pending item_pending queued_type2 work bound empty head_ne_tail nonzero_tail tail_matches_item retire_in_range'.split()) and not r['wait']
        assert r['stable_before_replay']==(j!=3) and r['stable_after_replay']==(j<2)
        assert r['post_head_tail_zero']==[True,False,None,None][j]
        assert r['post_stamps_same']==r['post_queued_type2']==[True,True,None,None][j]
        assert not list(decode(b[:408]+bytes(4)+b[412:]))
        if not i:print('synthetic',j,json.dumps(r))
for name in ('159','183','230'):
    p=next(Path('..').glob(name+('-*/captures/20261217-223427-*/179751830*gpu-reset-v1.bin' if name=='230' else '-*/gpu-reset-v1.bin')))
    entries=list(decode(p.read_bytes()))
    assert entries and all('index' not in row for row in entries)
    print('historical',name,entries)
print('PASS 8 synthetic records, 8 incomplete ignored, 3 historical files untagged')
