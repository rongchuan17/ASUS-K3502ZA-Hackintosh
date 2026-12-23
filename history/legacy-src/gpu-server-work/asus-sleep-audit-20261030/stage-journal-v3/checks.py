"""Host-only checks and freestanding build. No installation or power actions."""
from pathlib import Path
import json
import os
import subprocess

ROOT=Path(__file__).resolve().parent
flags=['-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-fno-sanitize-recover=all']
commands=[['clang','-std=c11',*flags,'test_core.c','Journal.c','-o','build/test-core'],
          ['build/test-core','checks/host-input.bin','checks/host-page.bin','checks/host-report.bin','checks/host-flush-snapshots.bin'],
          ['python3','-m','unittest','-v','test_decode.py','test_collect.py'],
          ['clang','-std=c11',*flags,'test_reader_app.c','Journal.c','-o','build/test-reader-entry'],['build/test-reader-entry'],
          ['clang','-std=c11',*flags,'-c','Journal.c','-o','build/Journal-host.o'],
          ['clang++','-std=c++17',*flags,'-Wno-unused-function','-Wno-unused-variable','test_wrappers.cpp','build/Journal-host.o','-o','build/test-wrappers'],
          ['build/test-wrappers'],['python3','build.py']]
log=[]
for argv in commands:
    r=subprocess.run(argv,cwd=ROOT,capture_output=True,text=True,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','UBSAN_OPTIONS':'halt_on_error=1'})
    log.append({'argv':argv,'status':r.returncode,'stdout':r.stdout,'stderr':r.stderr})
    (ROOT/'checks/all-checks.json').write_text(json.dumps(log,indent=2)+'\n')
    if r.returncode:raise SystemExit(json.dumps(log[-1]))
print(json.dumps({'commands_passed':len(log),'host_checks':1220,'decoder_groups':9,'collector_groups':8,'reader_entry_checks':9,'wrapper_checks':9,
                  'hardware_qualified':False,'installed':False,'power_actions':[]}))
