from pathlib import Path
import hashlib
import json
import plistlib
import subprocess
import os
import uuid

root=Path(__file__).resolve().parent
workspace=root.parents[1]
sdk=workspace/'asus-upgrade-latest/build/deps/MacKernelSDK'
zig=root.parent/'rtc-protocol-reader-v1/toolchain/zig-x86_64-macos-0.15.2/zig'
build=root/'build';build.mkdir(exist_ok=True)
subprocess.run(['python3',str(root/'prepare_case.py')],check=True)
case=json.loads((root/'case.json').read_text());identity=uuid.UUID(case['case_uuid'])
(root/'KernelCase.h').write_text('#define ASUS_KJ_CASE_STRING "'+str(identity)+'"\n#define ASUS_KJ_CASE_BYTES {'+','.join(f'0x{x:02x}' for x in identity.bytes)+'}\n')
name='ASUSJournalWrite';bid='org.asus.sleep.JournalWrite'
kext=build/(name+'.kext');contents=kext/'Contents';(contents/'MacOS').mkdir(parents=True,exist_ok=True)
info={'CFBundleExecutable':name,'CFBundleIdentifier':bid,'CFBundleName':name,'CFBundlePackageType':'KEXT',
      'CFBundleInfoDictionaryVersion':'6.0','CFBundleVersion':'1.0.0','CFBundleShortVersionString':'1.0.0',
      'OSBundleCompatibleVersion':'1.0.0','OSBundleRequired':'Root',
      'IOKitPersonalities':{name:{'CFBundleIdentifier':bid,'IOClass':name,'IOProviderClass':'IOPMrootDomain','IOMatchCategory':name}},
      'OSBundleLibraries':{f'com.apple.kpi.{x}':'10.0.0' for x in ['bsd','iokit','libkern','mach','unsupported']}}
(contents/'Info.plist').write_bytes(plistlib.dumps(info))
(build/'info.c').write_text('''#include <mach/mach_types.h>
extern kern_return_t ASUSJournalWrite_kern_start(kmod_info_t *,void *);
extern kern_return_t ASUSJournalWrite_kern_stop(kmod_info_t *,void *);
__attribute__((visibility("default"))) KMOD_EXPLICIT_DECL(org.asus.sleep.JournalWrite,"1.0.0",ASUSJournalWrite_kern_start,ASUSJournalWrite_kern_stop)
__private_extern__ kmod_start_func_t *_realmain=0;
__private_extern__ kmod_stop_func_t *_antimain=0;
__private_extern__ int _kext_apple_cc=__APPLE_CC__;
''')
flags=['-arch','x86_64','-mkernel','-nostdinc','-fno-builtin','-fno-common','-fno-stack-protector','-mmacosx-version-min=13.0',
       '-DKERNEL','-DKERNEL_PRIVATE','-DDRIVER_PRIVATE','-DAPPLE','-DNeXT','-DAPPLE_KEXT_ASSERTIONS=1',
       '-isystem',str(sdk/'Headers'),'-I',str(root),'-O2','-g','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-deprecated-declarations']
log=[]
def run(argv,env=None):
    r=subprocess.run(argv,capture_output=True,text=True,env=env)
    log.append({'argv':argv,'status':r.returncode,'stdout':r.stdout,'stderr':r.stderr})
    (root/'build-log.json').write_text(json.dumps(log,indent=2)+'\n')
    if r.returncode:raise RuntimeError(r.stderr)
run(['clang',*flags,'-std=c11','-c',str(build/'info.c'),'-o',str(build/'info.o')])
run(['clang',*flags,'-std=c11','-c',str(root/'Proof.c'),'-o',str(build/'Proof.o')])
run(['clang++',*flags,'-std=gnu++17','-nostdinc++','-fno-exceptions','-fno-rtti','-fapple-kext','-Wno-inconsistent-missing-override',
     '-c',str(root/'Writer.cpp'),'-o',str(build/'Writer.o')])
run(['clang++','-arch','x86_64','-mkernel','-nostdlib','-static','-Xlinker','-kext','-Xlinker','-export_dynamic',
     '-mmacosx-version-min=13.0',str(build/'info.o'),str(build/'Proof.o'),str(build/'Writer.o'),
     str(sdk/'Library/x86_64/libkmod.a'),'-lcc_kext','-o',str(contents/'MacOS'/name)])
run(['codesign','-f','-s','-',str(kext)])
run(['codesign','--verify','--strict','--verbose=2',str(kext)])
run(['dwarfdump','--uuid',str(contents/'MacOS'/name)])
environment=os.environ.copy();environment['ZIG_GLOBAL_CACHE_DIR']=str(build/'zig-global');environment['ZIG_LOCAL_CACHE_DIR']=str(build/'zig-local')
run([str(zig),'cc','-target','x86_64-uefi-msvc','-std=c11','-O2','-Wall','-Wextra','-Werror','-ffreestanding','-fno-builtin',
     '-fno-stack-protector','-mno-red-zone','-nostdlib','-s',str(root/'Reader.c'),'-o',str(build/'AsusKernelJournalRead.efi')],env=environment)
print(json.dumps({'kext':str(kext),'reader':str(build/'AsusKernelJournalRead.efi'),
                  'mach_uuid':log[-2]['stdout'].strip(),'hardware_tested':False,'installed':False}))
