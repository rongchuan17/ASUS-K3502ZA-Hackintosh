from pathlib import Path
import hashlib,json,subprocess,sys
HERE=Path(__file__).resolve().parent
mode=sys.argv[1];assert mode in ['asan','tsan']
inputs=[HERE/'HardwareAdmission.hpp',HERE/'CancelableForceWakeAck.hpp',HERE/'test.cpp']
sources=lambda:{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
before=sources()
flags='address,undefined' if mode=='asan' else 'thread'
exe=HERE/('test-'+mode);logs=[]
for argv in [['/usr/bin/clang++','-std=c++17','-O1','-g','-pthread','-fsanitize='+flags,str(HERE/'test.cpp'),'-o',str(exe)],[str(exe)]]:
    p=subprocess.run(argv,capture_output=True,text=True,timeout=60)
    logs.append({'argv':argv,'returncode':p.returncode,'stdout':p.stdout,'stderr':p.stderr})
    (HERE/(mode+'-log.json')).write_text(json.dumps(logs,indent=2)+'\n')
    assert p.returncode==0,p.stderr
result=json.loads(p.stdout)
assert sources()==before,'source changed during verification'
result['tested_source_sha256']=before
(HERE/(mode+'-result.json')).write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
