#!/usr/bin/env python3
"""Build in the workspace using the already present SDK. Never downloads/loads."""
from pathlib import Path
import hashlib
import json
import os
import plistlib
import subprocess

BASE=Path(__file__).resolve().parent
DEPS=Path.home()/'Documents/ChatGPT/服务器/work/asus-upgrade-latest/build/deps'
SDK=DEPS/'MacKernelSDK'
LILU=DEPS/'Lilu.kext/Contents/Resources'
VSMC=Path(os.environ.get('K35_VIRTUALSMC_SOURCE', '/private/tmp/VirtualSMC-1.3.8'))
OUT=BASE/'build'
OUT.mkdir(exist_ok=True)
assert (SDK/'Headers/IOKit/acpi/IOACPIPlatformDevice.h').is_file()
assert (VSMC/'VirtualSMCSDK/kern_vsmcapi.hpp').is_file()
name='AsusK35FanControl'
bundle=OUT/(name+'.kext')
contents=bundle/'Contents'
(contents/'MacOS').mkdir(parents=True,exist_ok=True)
identifier='org.local.asus.K35FanControl'
info={
 'CFBundleDevelopmentRegion':'en','CFBundleExecutable':name,
 'CFBundleIdentifier':identifier,'CFBundleInfoDictionaryVersion':'6.0',
 'CFBundleName':name,'CFBundlePackageType':'KEXT',
 'CFBundleShortVersionString':'1.0.8','CFBundleVersion':'1.0.8',
 'OSBundleCompatibleVersion':'1.0.8','OSBundleRequired':'Root',
 'IOKitPersonalities':{name:{
  'CFBundleIdentifier':identifier,'IOClass':name,'IOMatchCategory':name,
  'IOProviderClass':'IOACPIPlatformDevice','IONameMatch':'PNP0C14',
  'IOPropertyMatch':{'_UID':'ATK'},'IOProbeScore':500}},
 'OSBundleLibraries':{'com.apple.iokit.IOACPIFamily':'1.0.1',
  'as.vit9696.VirtualSMC':'1.3.8',
  **{f'com.apple.kpi.{n}':'10.0.0' for n in ('bsd','iokit','libkern','mach','unsupported')}}
}
(contents/'Info.plist').write_bytes(plistlib.dumps(info))
(OUT/'info.c').write_text('''#include <mach/mach_types.h>
extern kern_return_t _start(kmod_info_t *,void *);
extern kern_return_t _stop(kmod_info_t *,void *);
extern kern_return_t AsusK35FanControl_start(kmod_info_t *,void *);
extern kern_return_t AsusK35FanControl_stop(kmod_info_t *,void *);
__attribute__((visibility("default"))) KMOD_EXPLICIT_DECL(org.local.asus.K35FanControl,"1.0.8",_start,_stop)
__private_extern__ kmod_start_func_t *_realmain=AsusK35FanControl_start;
__private_extern__ kmod_stop_func_t *_antimain=AsusK35FanControl_stop;
__private_extern__ int _kext_apple_cc=__APPLE_CC__;
''')
log=[]
def run(argv):
 p=subprocess.run([str(a) for a in argv],capture_output=True,text=True)
 log.append({'argv':[str(a) for a in argv],'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr})
 (OUT/'build-log.json').write_text(json.dumps(log,indent=2)+'\n')
 if p.returncode: raise RuntimeError(p.stderr or p.stdout)
 return p.stdout
flags=['-arch','x86_64','-mkernel','-nostdinc','-fno-builtin','-fno-common','-fno-stack-protector',
 '-mmacosx-version-min=13.0','-DKERNEL','-DKERNEL_PRIVATE','-DDRIVER_PRIVATE','-DAPPLE','-DNeXT',
 '-isystem',SDK/'Headers','-O2','-g','-Wall','-Wextra','-Werror','-Wno-unused-parameter',
 '-Wno-deprecated-declarations','-Wno-inconsistent-missing-override']
run(['clang',*flags,'-c',OUT/'info.c','-o',OUT/'info.o'])
run(['clang++',*flags,'-std=c++17','-nostdinc++','-fno-exceptions','-fno-rtti','-fapple-kext',
 '-DPRODUCT_NAME=AsusK35FanControl','-isystem',LILU,'-isystem',VSMC,
 '-c',BASE/'src/AsusK35FanControl.cpp','-o',OUT/'driver.o'])
run(['clang++','-arch','x86_64','-mkernel','-nostdlib','-static','-Xlinker','-kext',
 '-Xlinker','-export_dynamic','-mmacosx-version-min=13.0',OUT/'info.o',OUT/'driver.o',
 SDK/'Library/x86_64/libkmod.a','-lcc_kext','-o',contents/'MacOS'/name])
run(['codesign','--force','--sign','-',bundle])
run(['codesign','--verify','--strict','--verbose=2',bundle])
run(['clang','-fobjc-arc','-Wall','-Wextra','-Werror','-O2','-framework','Foundation',
 '-framework','IOKit',BASE/'src/asusfan.m','-o',OUT/'asusfan'])
run(['codesign','--force','--sign','-',OUT/'asusfan'])
run(['codesign','--verify','--strict','--verbose=2',OUT/'asusfan'])
run(['clang','-fobjc-arc','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-O2',
 '-framework','Foundation','-framework','IOKit',BASE/'src/preflight.m','-o',OUT/'preflight'])
run(['clang','-std=c11','-Wall','-Wextra','-Werror','-O2','-framework','IOKit',
 BASE/'src/smcfan.c','-o',OUT/'smcfan'])
run(['clang++','-std=c++17','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-g',
 BASE/'tests/policy.cpp','-o',OUT/'policy-tests'])
print(run([OUT/'policy-tests']).strip())
run(['clang++','-std=c++17','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-g',
 BASE/'tests/tachometer.cpp','-o',OUT/'tachometer-tests'])
print(run([OUT/'tachometer-tests']).strip())
print(run([OUT/'asusfan','--help']).strip())
print(run(['dwarfdump','--uuid',contents/'MacOS'/name]).strip())
manifest={str(p.relative_to(BASE)):hashlib.sha256(p.read_bytes()).hexdigest()
          for p in sorted([*bundle.rglob('*'),OUT/'asusfan',OUT/'preflight',OUT/'smcfan']) if p.is_file()}
(OUT/'sha256.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('Built and signed; no driver loaded, no EFI modified.')
