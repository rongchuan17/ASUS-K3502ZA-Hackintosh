"""Collect summary-only diagnostics from the three live memory test programs."""
from pathlib import Path
import subprocess as sp,time,re,sys
P=Path('证据/soak');exe=Path('工具/memory').resolve()
tag=sys.argv[1];assert tag.isalnum()
for v in 'ABC':
    mem=(P/f'memory-{v}.log').read_text()
    pid=re.match('START pid=(\\d+)',mem)[1]
    assert 'phase=final' not in mem and 'phase=idle' in mem
    status=sp.check_output(['/bin/ps','-p',pid,'-o','pid=,comm='],text=True).strip().split(maxsplit=1)
    assert status[0]==pid and Path(status[1]).resolve()==exe,status
    dest=Path('证据')/f'{tag}-{v}.txt'
    with dest.open('x') as log:
        print(time.strftime('%F %T'),v,pid,'cycles',mem.count('phase=idle'),file=log)
        for tool in [['/usr/bin/leaks','--noContent','--nostacks','--groupByType'],['/usr/bin/vmmap','-summary','-wide']]:
            x=sp.run([*tool,pid],text=True,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=25)
            print(tool[0],x.returncode,file=log)
            lines=x.stdout.splitlines()
            if 'vmmap' in tool[0] and any('REGION TYPE' in a for a in lines):
                lines=lines[next(i for i,a in enumerate(lines) if 'REGION TYPE' in a):]
            print('\n'.join(lines[:100]),file=log)
        print(time.strftime('%F %T'),file=log)
    print(v,dest,[a for a in dest.read_text().splitlines() if 'leaks for' in a or 'Process ' in a or 'error' in a.lower()][:4])
