"""Execute production gate with host BAR/lock substitutes, never hardware."""
from pathlib import Path
import hashlib,json,subprocess,sys
ROOT=Path(__file__).resolve().parent
mode=sys.argv[1];assert mode in ['asan','tsan']
manifest=json.loads((ROOT/'input-manifest.json').read_text());base=Path(manifest['base'])/'src/NootedGreen/kern_gen11.cpp'
assert hashlib.sha256(base.read_bytes()).hexdigest()==manifest['files']['src/NootedGreen/kern_gen11.cpp']
text=base.read_text();a=text.index('void Gen11::v71EmrEnforcer(');b=text.index('// V74: Re-arm FOREVER',a);body=text[a:b]
start=body.index('\tuint32_t emrRcs = ');end=body.index('\n\t// 19/10:',start)
reads=body[start:end];assert reads.count('readReg32(')==3
start=body.index('\tif (v116DummyPhys) {');fragment=body[start:]
assert fragment.count('writeReg32(')==3 and fragment.count('readReg32(')==1
legacy='static void legacyV71(uint64_t v116DummyPhys,int v71Count){\n'+reads+'\n'+fragment+'\n}\n'
# Ring macros are fixed source definitions, independently checked by reference.
legacy=legacy.replace('RING_EMR(RENDER_RING_BASE)','0x20b4U').replace('RING_EMR(BLT_RING_BASE)','0x220b4U').replace('ERROR_GEN6','0x40a0U')
(ROOT/'legacy-v71-under-test.inc').write_text(legacy)
exe=ROOT/('test-gate-'+mode);san='address,undefined' if mode=='asan' else 'thread'
commands=[['/usr/bin/clang++','-std=c++17','-O1','-g','-pthread','-fsanitize='+san,'-fno-omit-frame-pointer',str(ROOT/'test-gate.cpp'),'-o',str(exe)],[str(exe)]]
log=[]
for argv in commands:
    result=subprocess.run(argv,capture_output=True,text=True,timeout=60)
    log.append({'argv':argv,'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr})
    (ROOT/(mode+'-commands.json')).write_text(json.dumps(log,indent=2)+'\n')
    assert result.returncode==0,result.stderr or result.stdout
report=json.loads(result.stdout);assert report['all_passed']
report['production_gate_sha256']=hashlib.sha256((ROOT/'V71HardwareGate.hpp').read_bytes()).hexdigest()
report['legacy_source_sha256']=hashlib.sha256(base.read_bytes()).hexdigest()
(ROOT/(mode+'-result.json')).write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
