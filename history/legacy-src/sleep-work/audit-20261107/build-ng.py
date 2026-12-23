"""Build NootedGreen from src/NootedGreen-pm-repair. Usage: python3 build-ng.py"""
from pathlib import Path
import json, plistlib, re, subprocess, hashlib, os, time

ROOT = Path('/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题')
SRC = ROOT / 'src/NootedGreen-pm-repair'
DEPS = Path('/Users/a123456/Documents/ChatGPT/服务器/work/asus-upgrade-latest/build/deps')
SDK = DEPS / 'MacKernelSDK'
LILU = DEPS / 'Lilu.kext/Contents/Resources'
assert SDK.is_dir() and LILU.is_dir()

ts = time.strftime('%Y%m%d-%H%M%S')
OUTDIR = ROOT / 'work/audit-20261107' / ('ng-build-' + ts)
BUILD = OUTDIR / 'build'
TMP = BUILD / 'objects'
OUT = BUILD / 'NootedGreen.kext'
C = OUT / 'Contents'
TMP.mkdir(parents=True)
(C / 'MacOS').mkdir(parents=True)

def source_manifest():
    return {str(p.relative_to(SRC)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(SRC.rglob('*')) if p.is_file()}
before = source_manifest()
(BUILD / 'source-manifest-before.json').write_text(json.dumps(before, sort_keys=True, indent=2) + '\n')

text = (SRC / 'Info.plist').read_text()
for k, v in {'PRODUCT_BUNDLE_IDENTIFIER': 'com.StezzaPilot.NootedGreen',
             'PRODUCT_NAME:rfc1034identifier': 'NootedGreen',
             'PRODUCT_NAME': 'NootedGreen',
             'EXECUTABLE_NAME': 'NootedGreen',
             'MODULE_VERSION': '1.0.0',
             'CURRENT_PROJECT_VERSION': '1.0.0',
             'DEVELOPMENT_LANGUAGE': 'en',
             'MODULE_NAME': 'com.StezzaPilot.NootedGreen'}.items():
    text = text.replace('$(' + k + ')', v)
(C / 'Info.plist').write_text(text)
plistlib.loads(text.encode())

(TMP / 'info.c').write_text(
    '#include <mach/mach_types.h>\n'
    'extern kern_return_t NootedGreen_kern_start(kmod_info_t *,void *);\n'
    'extern kern_return_t NootedGreen_kern_stop(kmod_info_t *,void *);\n'
    '__attribute__((visibility("default"))) KMOD_EXPLICIT_DECL(com.StezzaPilot.NootedGreen,"1.0.0",NootedGreen_kern_start,NootedGreen_kern_stop)\n'
    '__private_extern__ kmod_start_func_t *_realmain=0;\n'
    '__private_extern__ kmod_stop_func_t *_antimain=0;\n'
    '__private_extern__ int _kext_apple_cc=__APPLE_CC__;\n')

flags = ['-arch','x86_64','-mkernel','-nostdinc','-fno-builtin','-fno-common',
         '-fno-stack-protector','-mmacosx-version-min=13.0','-mmmx','-msse','-msse2',
         '-DKERNEL','-DKERNEL_PRIVATE','-DDRIVER_PRIVATE','-DAPPLE','-DNeXT','-DDEBUG=1',
         '-DAPPLE_KEXT_ASSERTIONS=1','-DPRODUCT_NAME=NootedGreen','-DMODULE_VERSION=1.0.0',
         '-isystem', str(SDK/'Headers'), '-I' + str(LILU), '-O2', '-g']

log = []
def run(argv):
    p = subprocess.run(argv, capture_output=True, text=True,
                       env={**os.environ, 'SOURCE_DATE_EPOCH': '1793638800'})
    log.append({'argv': argv, 'returncode': p.returncode, 'stdout': p.stdout, 'stderr': p.stderr})
    (BUILD / 'log.json').write_text(json.dumps(log, indent=2) + '\n')
    if p.returncode != 0:
        print('BUILD FAILED at:', ' '.join(argv))
        print(p.stderr[-4000:])
        raise SystemExit(1)
    return p.stdout

run(['/usr/bin/clang', *flags, '-c', str(TMP/'info.c'), '-o', str(TMP/'info.o')])
names = 'DisplayMergeNub DYLDPatches Firmware FirmwareADLP HDMI IntelDPLinkTraining kern_gen11 kern_genx kern_green kern_patcherplus kern_start kern_xepm'.split()
for source in [*(SRC/(n+'.cpp') for n in names), LILU/'Library/plugin_start.cpp']:
    run(['/usr/bin/clang++', *flags, '-std=gnu++17', '-nostdinc++', '-fno-exceptions',
         '-fno-rtti', '-fapple-kext', '-Wno-deprecated-declarations',
         '-Wno-inconsistent-missing-override', '-Wno-unused-parameter',
         '-c', str(source), '-o', str(TMP/(source.stem+'.o'))])

binary = C/'MacOS/NootedGreen'
run(['/usr/bin/clang++','-arch','x86_64','-mkernel','-nostdlib','-static','-Xlinker',
     '-kext','-Xlinker','-export_dynamic','-mmacosx-version-min=13.0',
     *[str(p) for p in sorted(TMP.glob('*.o'))], str(SDK/'Library/x86_64/libkmod.a'),
     '-lcc_kext','-o', str(binary)])
run(['/usr/bin/codesign','-f','-s','-', str(OUT)])
run(['/usr/bin/codesign','--verify','--strict', str(OUT)])
uid = re.search(r'UUID: (\S+)', run(['/usr/bin/dwarfdump','--uuid', str(binary)]))[1]

after = source_manifest()
if after != before:
    print('SOURCE DRIFT DETECTED')
    raise SystemExit(1)

result = {'module_uuid': uid, 'sha256': hashlib.sha256(binary.read_bytes()).hexdigest(),
          'kext': str(OUT), 'outdir': str(OUTDIR)}
(BUILD / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
print('BUILD OK')
print('UUID:', uid)
print('SHA256:', result['sha256'])
print('OUTDIR:', OUTDIR)
