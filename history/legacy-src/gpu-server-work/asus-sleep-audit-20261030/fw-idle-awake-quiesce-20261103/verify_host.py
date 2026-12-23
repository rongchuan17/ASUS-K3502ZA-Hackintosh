from pathlib import Path
import hashlib,json,subprocess,sys
HERE=Path(__file__).resolve().parent
mode=sys.argv[1];assert mode in ['asan','tsan']
names=['PeriodicThreadCall.hpp','FwAwakeQuiesceRuntime.inc','test-awake.cpp','MockTimerRuntime.inc']
sources=lambda:{n:hashlib.sha256((HERE/n).read_bytes()).hexdigest() for n in names}
before=sources();s=(HERE/'FwAwakeQuiesceRuntime.inc').read_text();(HERE/'runtime-under-test.inc').write_text(s[:s.index('struct Status {')]+'\n}\n')
exe=HERE/('test-awake-'+mode);flag='address,undefined' if mode=='asan' else 'thread'
cases=['pending-cancel','body-inflight','epilogue-inflight','actual-once','concurrent-duplicate-close','allocation-failure']
commands=[['/usr/bin/clang++','-std=c++17','-O1','-g','-pthread','-fsanitize='+flag,str(HERE/'test-awake.cpp'),'-o',str(exe)]]+[[str(exe),n] for n in cases]
logs=[]
for argv in commands:
    p=subprocess.run(argv,capture_output=True,text=True,timeout=60)
    logs.append({'argv':argv,'returncode':p.returncode,'stdout':p.stdout,'stderr':p.stderr})
    (HERE/(mode+'-commands.json')).write_text(json.dumps(logs,indent=2)+'\n')
    assert p.returncode==0,p.stderr or p.stdout
assert sources()==before
result={'scenarios':len(cases),'all_passed':True,'results':[json.loads(x['stdout']) for x in logs[1:]],'source_sha256':before,'scope':'Actual ownership/start/close code; memory body and ONCE runtime stand-ins; no kernel/hardware execution'}
(HERE/(mode+'-result.json')).write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({'scenarios':len(cases),'all_passed':True}))
