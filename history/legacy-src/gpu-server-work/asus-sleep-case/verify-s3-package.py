from pathlib import Path
import ast, difflib, hashlib, importlib.util, json, re, shutil, struct, subprocess
src = Path('work/sleepdiag-s3-project/src')
base = Path('work/sleepdiag-s2-project/src')
pkg = Path('work/asus-sleep-case/s3-package')
binary = Path('work/sleepdiag-s3-project/build/NootedGreen.kext')
files = lambda root: {f.relative_to(root) for f in root.rglob('*') if f.is_file()}
assert files(src) == files(base)
changed = [str(f) for f in files(src) if (src/f).read_bytes() != (base/f).read_bytes()]
assert changed == ['NootedGreen/kern_gen11.cpp']
s2 = (base/changed[0]).read_text(); s3 = (src/changed[0]).read_text()
restored = s3[:s3.index('// S3：独立有界记录')] + s3[s3.index('static bool asusHasUsableBootMode'):]
restored = re.sub(r'            // 发布已有计数器.*?(?=            sleepDiagRoot->setProperty\("asus-sleepdiag-nvramfix-state")', '', restored, flags=re.S)
restored = re.sub(r'        // S3：只在本机.*?(?=\t\tinjectAcceleratorPersonality\(true\);)', '', restored, flags=re.S)
restored = restored.replace('"s3-v10-base"', '"s2-v10-base"')
restored = re.sub(r'^    asusPowerTraceS3\([^\n]+\);\n', '', restored, flags=re.M)
for name in ['Pause', 'Resume']:
    restored = restored.replace(f'    const auto result = FunctionCast(xeS5{name}, gOrgS5{name})(that);\n    return result;', f'\treturn FunctionCast(xeS5{name}, gOrgS5{name})(that);')
assert ''.join(restored.split()) == ''.join(s2.split()), 'Unexpected functional source changes'
(pkg/'S2-to-S3.patch').write_text(''.join(difflib.unified_diff(s2.splitlines(True), s3.splitlines(True), fromfile='S2/'+changed[0], tofile='S3/'+changed[0])))
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(binary)],check=True)
uuid=subprocess.check_output(['/usr/bin/dwarfdump','--uuid',str(binary/'Contents/MacOS/NootedGreen')],text=True).split()[1]
identity=dict(build='s3-v10-base',uuid=uuid,binary_sha256=hashlib.sha256((binary/'Contents/MacOS/NootedGreen').read_bytes()).hexdigest(),base_build='s2-v10-base',base_uuid='19180114-1107-3D19-9E5A-778867852257',changed_source_files=changed,expected_tgl_accelerator_uuid='BA3AA1C0-FE6B-33B3-9D85-73F848394E3D',expected_route_mask=63,installed=False,tested_on_hardware=False)
(pkg/'build-identity.json').write_text(json.dumps(identity,indent=2)+'\n')
shutil.copytree(binary,pkg/'NootedGreen.kext',dirs_exist_ok=True)
shutil.copytree(src,pkg/'src',dirs_exist_ok=True)
shutil.copyfile('work/asus-sleep-case/s3-build.log',pkg/'build.log')
for f in pkg.glob('*.py'):ast.parse(f.read_text())
spec=importlib.util.spec_from_file_location('decoder',pkg/'power_trace_s3.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
buf=bytearray(5152);struct.pack_into('<8I',buf,0,0x33505341,3,128,130,40,0,0,0)
for seq,ev in [(1,70),(129,70),(130,71),(128,85)]:
    struct.pack_into('<IIQ6I',buf,32+(seq-1)%128*40,seq,ev,seq*1000,123,2,0,0,seq,0)
render=lambda data:'"asus-power-trace-s3" = <'+data.hex()+'>\n"asus-power-push-s3" = <78563412>'
result=m.decode(render(buf));assert [e['sequence'] for e in result['events']]==[128,129,130]
assert result['live_counters']['push']==0x12345678
assert result['events'][-1]['ior_return_hex']=='0x00000000'
struct.pack_into('<I',buf,32+(130-1)%128*40+32,0)
assert [e['sequence'] for e in m.decode(render(buf))['events']]==[128,129]
wrong=buf[:];struct.pack_into('<I',wrong,4,2)
for bad in ['', '"asus-power-trace-s3" = <00>',render(wrong),render(buf)+'\n"asus-power-submit-s3" = <01>']:
    try:m.decode(bad)
    except ValueError:pass
    else:raise AssertionError('Invalid input accepted')
verification=dict(compilation='passed',codesign='passed',changed_source_files=changed,baseline_recovery_after_removing_diagnostics='passed',parser_syntax='passed',decoder_ring_wrap='passed',decoder_live_counter='passed',decoder_partial_record='passed',decoder_invalid_input='passed',hardware_validation='not performed')
(pkg/'verification.json').write_text(json.dumps(verification,indent=2)+'\n')
print(json.dumps(identity,indent=2));print('Verification passed')
