from pathlib import Path
import subprocess,plistlib,json,hashlib
p=Path(__file__).resolve().parent
workspace=p.parents[1]
deps=workspace/'asus-upgrade-latest/build/deps'
# Reuse existing pinned local dependencies; never fetch or install.
assert (deps/'MacKernelSDK/Headers').is_dir()
lilu=deps/'Lilu.kext/Contents/Resources';sdk=deps/'MacKernelSDK'
build=p/'build';build.mkdir(exist_ok=True);kext=build/'ASUSRTCObserve.kext';contents=kext/'Contents';(contents/'MacOS').mkdir(parents=True,exist_ok=True)
name='ASUSRTCObserve';bid='org.asus.sleep.RTCObserve'
info={'CFBundleDevelopmentRegion':'en','CFBundleExecutable':name,'CFBundleIdentifier':bid,'CFBundleInfoDictionaryVersion':'6.0','CFBundleName':name,'CFBundlePackageType':'KEXT','CFBundleShortVersionString':'1.0.0','CFBundleVersion':'1.0.0','OSBundleRequired':'Root','OSBundleCompatibleVersion':'1.0.0','IOKitPersonalities':{name:{'CFBundleIdentifier':bid,'IOClass':name,'IOMatchCategory':name,'IOProviderClass':'IOResources','IOResourceMatch':'IOKit'}},'OSBundleLibraries':{'as.vit9696.Lilu':'1.7.3',**{f'com.apple.kpi.{x}':'10.0.0' for x in ['bsd','dsep','iokit','libkern','mach','unsupported']}}}
(contents/'Info.plist').write_bytes(plistlib.dumps(info))
(build/'info.c').write_text('''#include <mach/mach_types.h>
extern kern_return_t ASUSRTCObserve_kern_start(kmod_info_t *,void *);
extern kern_return_t ASUSRTCObserve_kern_stop(kmod_info_t *,void *);
__attribute__((visibility("default"))) KMOD_EXPLICIT_DECL(org.asus.sleep.RTCObserve,"1.0.0",ASUSRTCObserve_kern_start,ASUSRTCObserve_kern_stop)
__private_extern__ kmod_start_func_t *_realmain=0;
__private_extern__ kmod_stop_func_t *_antimain=0;
__private_extern__ int _kext_apple_cc=__APPLE_CC__;
''')
flags=['-arch','x86_64','-mkernel','-nostdinc','-fno-builtin','-fno-common','-fno-stack-protector','-mmacosx-version-min=13.0','-DKERNEL','-DKERNEL_PRIVATE','-DDRIVER_PRIVATE','-DAPPLE','-DNeXT','-DDEBUG=1','-DAPPLE_KEXT_ASSERTIONS=1','-DPRODUCT_NAME='+name,'-DMODULE_VERSION=1.0.0','-isystem',str(sdk/'Headers'),'-I'+str(lilu),'-O2','-g']
cpp=['-std=gnu++17','-nostdinc++','-fno-exceptions','-fno-rtti','-fapple-kext','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-inconsistent-missing-override','-Wno-deprecated-declarations']
log=[]
def run(args):
 r=subprocess.run(args,capture_output=True,text=True);log.append({'argv':args,'status':r.returncode,'stdout':r.stdout,'stderr':r.stderr});(p/'build-log.json').write_text(json.dumps(log,indent=2)+'\n')
 if r.returncode:raise RuntimeError(r.stderr)
run(['clang',*flags,'-c',str(build/'info.c'),'-o',str(build/'info.o')])
for src,out in [(p/'src/Observer.cpp',build/'Observer.o'),(lilu/'Library/plugin_start.cpp',build/'plugin_start.o')]:run(['clang++',*flags,*cpp,'-c',str(src),'-o',str(out)])
run(['clang++','-arch','x86_64','-mkernel','-nostdlib','-static','-Xlinker','-kext','-Xlinker','-export_dynamic','-mmacosx-version-min=13.0',str(build/'info.o'),str(build/'Observer.o'),str(build/'plugin_start.o'),str(sdk/'Library/x86_64/libkmod.a'),'-lcc_kext','-o',str(contents/'MacOS'/name)])
run(['codesign','-f','-s','-',str(kext)])
run(['codesign','--verify','--strict','--verbose=2',str(kext)])
run(['dwarfdump','--uuid',str(contents/'MacOS'/name)])
print(log[-1]['stdout'].strip())
print('build and strict signature verification passed; not installed')
