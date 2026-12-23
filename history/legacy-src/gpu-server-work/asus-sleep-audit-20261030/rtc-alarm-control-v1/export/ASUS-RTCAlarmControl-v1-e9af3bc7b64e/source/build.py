"""Build the read-only inspector; never install."""
from pathlib import Path
import hashlib,json,plistlib,subprocess,re
ROOT=Path(__file__).resolve().parent
DEPS=ROOT.parents[1]/'asus-upgrade-latest/build/deps';SDK=DEPS/'MacKernelSDK';LILU=DEPS/'Lilu.kext/Contents/Resources'
NAME='ASUSRTCAlarmCheck';BID='org.asus.sleep.RTCAlarmCheck';BUILD=ROOT/'build';BUILD.mkdir(exist_ok=True)
case=json.loads((ROOT/'case.json').read_text());(ROOT/'Case.h').write_text('#define ASUS_CASE_UUID "'+case['case_uuid']+'"\n')
C=BUILD/(NAME+'.kext')/'Contents';(C/'MacOS').mkdir(parents=True,exist_ok=True)
info={'CFBundleExecutable':NAME,'CFBundleIdentifier':BID,'CFBundleName':NAME,'CFBundlePackageType':'KEXT','CFBundleInfoDictionaryVersion':'6.0','CFBundleVersion':'1.0.0','CFBundleShortVersionString':'1.0.0','OSBundleCompatibleVersion':'1.0.0','OSBundleRequired':'Root','IOKitPersonalities':{NAME:{'CFBundleIdentifier':BID,'IOClass':NAME,'IOProviderClass':'IOPMrootDomain','IOMatchCategory':NAME}},'OSBundleLibraries':{'as.vit9696.Lilu':'1.7.3',**{f'com.apple.kpi.{x}':'10.0.0' for x in ['bsd','dsep','iokit','libkern','mach','unsupported']}}}
(C/'Info.plist').write_bytes(plistlib.dumps(info))
(BUILD/'info.c').write_text('#include <mach/mach_types.h>\nextern kern_return_t ASUSRTCAlarmCheck_kern_start(kmod_info_t *,void *);\nextern kern_return_t ASUSRTCAlarmCheck_kern_stop(kmod_info_t *,void *);\n__attribute__((visibility("default"))) KMOD_EXPLICIT_DECL(org.asus.sleep.RTCAlarmCheck,"1.0.0",ASUSRTCAlarmCheck_kern_start,ASUSRTCAlarmCheck_kern_stop)\n__private_extern__ kmod_start_func_t *_realmain=0;\n__private_extern__ kmod_stop_func_t *_antimain=0;\n__private_extern__ int _kext_apple_cc=__APPLE_CC__;\n')
flags=['-arch','x86_64','-mkernel','-nostdinc','-fno-builtin','-fno-common','-fno-stack-protector','-mno-red-zone','-mmacosx-version-min=13.0','-DKERNEL','-DKERNEL_PRIVATE','-DDRIVER_PRIVATE','-DAPPLE','-DNeXT','-DAPPLE_KEXT_ASSERTIONS=1','-DPRODUCT_NAME='+NAME,'-DMODULE_VERSION=1.0.0','-DLILU_CUSTOM_IOKIT_INIT','-isystem',str(SDK/'Headers'),'-I',str(LILU),'-I',str(ROOT),'-O2','-g','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-deprecated-declarations']
log=[]
def run(argv):
 r=subprocess.run(argv,capture_output=True,text=True);log.append({'argv':argv,'returncode':r.returncode,'stdout':r.stdout,'stderr':r.stderr});(ROOT/'build-log.json').write_text(json.dumps(log,indent=2)+'\n');assert r.returncode==0,r.stderr;return r.stdout
objects=[]
for src in (BUILD/'info.c',ROOT/'Inspector.cpp',LILU/'Library/plugin_start.cpp'):
 target=BUILD/(src.stem+'.o');objects.append(str(target));cpp=src.suffix=='.cpp';extra=['-std=gnu++17','-nostdinc++','-fno-exceptions','-fno-rtti','-fapple-kext','-Wno-inconsistent-missing-override'] if cpp else ['-std=c11'];run(['clang++' if cpp else 'clang',*flags,*extra,'-c',str(src),'-o',str(target)])
binary=C/'MacOS'/NAME
run(['clang++','-arch','x86_64','-mkernel','-nostdlib','-static','-Xlinker','-kext','-Xlinker','-export_dynamic','-mmacosx-version-min=13.0',*objects,str(SDK/'Library/x86_64/libkmod.a'),'-lcc_kext','-o',str(binary)])
run(['codesign','-f','-s','-',str(C.parent)]);run(['codesign','--verify','--strict','--verbose=2',str(C.parent)]);uid=run(['dwarfdump','--uuid',str(binary)]);result={'module_uuid':re.search(r'UUID: (\S+)',uid)[1],'module_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'kext':str(C.parent),'installed':False,'power_actions':[]};(ROOT/'build-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
