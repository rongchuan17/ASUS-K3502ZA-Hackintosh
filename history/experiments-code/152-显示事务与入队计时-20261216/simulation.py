from pathlib import Path
import contextlib,io,json,guard,struct
raw=next(Path('..').glob('142-*/detail.bin')).read_bytes()
d=json.loads(next(Path('..').glob('142-*/live.json')).read_text())
v='bcs5-ctx2-q5-slot3-gt1-q6-q7'
meta=json.loads(Path('候选/q7/candidate-build/result.json').read_text())
def fake(*args):
 if 'kern.bootsessionuuid' in args:return d['session']
 if 'kern.boottime' in args:return 'sec = 4102444800'
 if 'showloaded' in args:return 'NootedGreen '+meta['module_uuid']
 assert args[0]=='/usr/sbin/ioreg'
 values={'q5':raw[:2051*8],'q6':raw[2051*8:],'q4':bytes(642*8),'q3':bytes(1032*8),'q2':bytes(517*8),'gt1':bytes(261*8)}
 return '\n'.join(['"xe-q7-'+k+'" = <'+Path(k+'.bin').read_bytes().hex()+'>' for k in ('push','display')]+['"asus-bcs-wake-source-build" = "v9bf2-'+v+'"']+['"xe-'+k+'-trace" = <'+b.hex()+'>' for k,b in values.items()]+['"xe-'+k+'" = '+str(val) for k,val in d['counters'].items()])
guard.read=fake
out=io.StringIO()
with contextlib.redirect_stdout(out):rc=guard.main(v)
r=json.loads(out.getvalue())
print(rc,r['issues'],r['variant'],len(r['q6']['rows']),r['q6']['excluded'])
assert not rc and r['variant']==v and len(r['q6']['rows'])==2048

assert [len(r['q7'][k]['rows']) for k in ('push','display')]==[4096,2048]
print('Q7 simulated decode PASS')
