"""Build isolated diagnostic candidate from existing pinned dependencies. Never install."""
from pathlib import Path
import hashlib
import json
import os
import plistlib
import subprocess

ROOT=Path(__file__).resolve().parent
WORK=ROOT.parents[1]
DEPS=WORK/'asus-upgrade-latest/build/deps'
SDK=DEPS/'MacKernelSDK'
LILU=DEPS/'Lilu.kext/Contents/Resources'
ZIG=ROOT.parent/'rtc-protocol-reader-v1/toolchain/zig-x86_64-macos-0.15.2/zig'
BUILD=ROOT/'build';BUILD.mkdir(exist_ok=True)
NAME='ASUSStageJournal';BID='org.asus.sleep.StageJournal'
CONTENTS=BUILD/(NAME+'.kext')/'Contents';(CONTENTS/'MacOS').mkdir(parents=True,exist_ok=True)
info={'CFBundleExecutable':NAME,'CFBundleIdentifier':BID,'CFBundleName':NAME,'CFBundlePackageType':'KEXT',
      'CFBundleInfoDictionaryVersion':'6.0','CFBundleVersion':'1.0.0','CFBundleShortVersionString':'1.0.0',
      'OSBundleCompatibleVersion':'1.0.0','OSBundleRequired':'Root',
      'IOKitPersonalities':{NAME:{'CFBundleIdentifier':BID,'IOClass':NAME,'IOProviderClass':'IOPMrootDomain','IOMatchCategory':NAME}},
      'OSBundleLibraries':{'as.vit9696.Lilu':'1.7.3',**{f'com.apple.kpi.{x}':'10.0.0' for x in ['bsd','dsep','iokit','libkern','mach','unsupported']}}}
(CONTENTS/'Info.plist').write_bytes(plistlib.dumps(info))
(BUILD/'info.c').write_text('''#include <mach/mach_types.h>
extern kern_return_t ASUSStageJournal_kern_start(kmod_info_t *,void *);
extern kern_return_t ASUSStageJournal_kern_stop(kmod_info_t *,void *);
__attribute__((visibility("default"))) KMOD_EXPLICIT_DECL(org.asus.sleep.StageJournal,"1.0.0",ASUSStageJournal_kern_start,ASUSStageJournal_kern_stop)
__private_extern__ kmod_start_func_t *_realmain=0;
__private_extern__ kmod_stop_func_t *_antimain=0;
__private_extern__ int _kext_apple_cc=__APPLE_CC__;
''')
plugin=(LILU/'Library/plugin_start.cpp').read_text()
old='EXPORT extern "C" kern_return_t ADDPR(kern_start)(kmod_info_t *, void *) {'
assert old in plugin
plugin=plugin.replace(old,'extern "C" void asus_stage_module_info(kmod_info_t *);\nEXPORT extern "C" kern_return_t ADDPR(kern_start)(kmod_info_t *info, void *) {\n\tasus_stage_module_info(info);')
(BUILD/'plugin_start.cpp').write_text(plugin)
flags=['-arch','x86_64','-mkernel','-nostdinc','-fno-builtin','-fno-common','-fno-stack-protector',
       '-mno-red-zone','-mno-sse','-mno-sse2','-mno-mmx','-msoft-float','-fno-optimize-sibling-calls',
       '-mmacosx-version-min=13.0','-DKERNEL','-DKERNEL_PRIVATE','-DDRIVER_PRIVATE','-DAPPLE','-DNeXT',
       '-DAPPLE_KEXT_ASSERTIONS=1','-DPRODUCT_NAME='+NAME,'-DMODULE_VERSION=1.0.0','-DLILU_CUSTOM_IOKIT_INIT',
       '-isystem',str(SDK/'Headers'),'-I',str(LILU),'-I',str(ROOT),'-O2','-g','-fstack-usage',
       '-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-deprecated-declarations','-Wframe-larger-than=1024']
log=[]
def run(argv,env=None):
    r=subprocess.run(argv,capture_output=True,text=True,env=env)
    log.append({'argv':argv,'status':r.returncode,'stdout':r.stdout,'stderr':r.stderr})
    (ROOT/'build-log.json').write_text(json.dumps(log,indent=2)+'\n')
    if r.returncode:raise RuntimeError(r.stderr)
objects=[]
for source in [BUILD/'info.c',ROOT/'Journal.c',ROOT/'Export.c',ROOT/'Observer.cpp',BUILD/'plugin_start.cpp']:
    target=BUILD/(source.stem+'.o');objects.append(str(target));cpp=source.suffix=='.cpp'
    extra=['-std=gnu++17','-nostdinc++','-fno-exceptions','-fno-rtti','-fapple-kext','-Wno-inconsistent-missing-override'] if cpp else ['-std=c11']
    run(['clang++' if cpp else 'clang',*flags,*extra,'-c',str(source),'-o',str(target)])
run(['clang++','-arch','x86_64','-mkernel','-nostdlib','-static','-Xlinker','-kext','-Xlinker','-export_dynamic',
     '-mmacosx-version-min=13.0',*objects,str(SDK/'Library/x86_64/libkmod.a'),'-lcc_kext','-o',str(CONTENTS/'MacOS'/NAME)])
run(['codesign','-f','-s','-',str(CONTENTS.parent)])
run(['codesign','--verify','--strict','--verbose=2',str(CONTENTS.parent)])
run(['dwarfdump','--uuid',str(CONTENTS/'MacOS'/NAME)])
run([str(ZIG),'cc','-target','x86_64-uefi-msvc','-std=c11','-O2','-Wall','-Wextra','-Werror','-ffreestanding','-fno-builtin',
     '-fno-stack-protector','-mno-red-zone','-nostdlib','-s',str(ROOT/'Reader.c'),str(ROOT/'Journal.c'),'-o',str(BUILD/'AsusStageJournalRead.efi')],
    env={**os.environ,'ZIG_GLOBAL_CACHE_DIR':str(BUILD/'zig-global'),'ZIG_LOCAL_CACHE_DIR':str(BUILD/'zig-local')})
result={'kext':str(CONTENTS.parent),'reader':str(BUILD/'AsusStageJournalRead.efi'),
        'uuid':log[-2]['stdout'].strip(),'module_sha256':hashlib.sha256((CONTENTS/'MacOS'/NAME).read_bytes()).hexdigest(),
        'installed':False,'hardware_qualified':False,'sleep_authorized':False}
(ROOT/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
