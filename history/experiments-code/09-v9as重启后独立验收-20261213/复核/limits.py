"""Check intermediate in-flight limits under the same 6 s workload."""
from pathlib import Path
p=Path(__file__).resolve().parent
script=(p/'paired.py').read_text().replace('[0,1,1,0,0,1]','[0,1,3,2,1,2,0,3,2,3,1,0]').replace("f'pair","f'limit").replace("'paired.json'","'limits.json'").replace('for v in (0,1)','for v in (0,1,2,3)').replace('time.sleep(1)','time.sleep(2)').replace('    start=time.monotonic()',"""    with (ev/'env.txt').open('a') as log:
        print(i,pace,time.strftime('%H:%M:%S'),file=log,flush=True)
        sp.run(['pmset','-g','therm'],stdout=log,stderr=log,timeout=5)
        for line in sp.check_output(['ps','-axo','pcpu,rss,comm'],text=True).splitlines():
            if line.endswith('/WindowServer'):print('WindowServer',line.split()[:2],file=log)
    start=time.monotonic()""")
exec(script)
