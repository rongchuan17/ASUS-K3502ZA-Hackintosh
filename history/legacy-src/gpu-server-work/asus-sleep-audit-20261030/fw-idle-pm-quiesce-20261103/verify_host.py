from pathlib import Path
import hashlib,json,subprocess,sys
HERE=Path(__file__).resolve().parent
mode=sys.argv[1];assert mode in ['asan','tsan']
inputs=['HardwareAdmission.hpp','PeriodicThreadCall.hpp','FwIdleRelease.hpp','FwIdlePmRuntime.inc','test-runtime.cpp','MockTimerRuntime.inc']
hashes=lambda:{n:hashlib.sha256((HERE/n).read_bytes()).hexdigest() for n in inputs}
before=hashes();runtime=(HERE/'FwIdlePmRuntime.inc').read_text();runtime=runtime[:runtime.index('void installIoAccel(')]+'\n}\n'
(HERE/'runtime-under-test.inc').write_text(runtime)
flags='address,undefined' if mode=='asan' else 'thread';exe=HERE/('test-runtime-'+mode)
commands=[['/usr/bin/clang++','-std=c++17','-O1','-g','-pthread','-fsanitize='+flags,str(HERE/'test-runtime.cpp'),'-o',str(exe)]]
cases=['late-start','foreign-and-false','inflight-cancel','unavailable-device','duplicate-close-stop','actual-once-callback']
commands += [[str(exe),name] for name in cases];logs=[]
for argv in commands:
    p=subprocess.run(argv,capture_output=True,text=True,timeout=60)
    logs.append({'argv':argv,'returncode':p.returncode,'stdout':p.stdout,'stderr':p.stderr})
    (HERE/(mode+'-commands.json')).write_text(json.dumps(logs,indent=2)+'\n')
    assert p.returncode==0,p.stderr or p.stdout
assert hashes()==before,'source changed during validation'
result={'scenarios':len(cases),'all_passed':True,'results':[json.loads(x['stdout']) for x in logs[1:]],'tested_source_sha256':before,'scope':'actual production tick/start/bind/quiesce/wrappers extracted; user memory/locks/timer substitutes; no native images executed'}
(HERE/(mode+'-result.json')).write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'scenarios':len(cases),'all_passed':True}))
