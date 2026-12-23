#!/usr/bin/env python3
"""Build the LoginWindow agent and native root credential broker."""
from pathlib import Path
import plistlib
import subprocess
import sys

BASE=Path(__file__).resolve().parent
SRC=BASE/'src'
OUT=BASE/'build'
def run(args):
    subprocess.run([str(x) for x in args],check=True)
cflags=['-arch','x86_64','-O2','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-I',SRC]
frameworks=['-framework','Foundation','-framework','SystemConfiguration','-framework','Security']

def build_client(output, *, diagnostics=False):
    app=output/'ASUS指纹登录.app'
    binary=app/'Contents/MacOS/ASUS指纹登录'
    binary.parent.mkdir(parents=True,exist_ok=True)
    version,build=('1.0.5','5') if diagnostics else ('1.0.6','6')
    flags=['-DFT_UI_DIAGNOSTICS'] if diagnostics else []
    info={'CFBundleIdentifier':'org.local.asus.ft9366-prelogin.app','CFBundleExecutable':'ASUS指纹登录',
          'CFBundleName':'ASUS指纹登录','CFBundleDisplayName':'ASUS指纹登录',
          'CFBundlePackageType':'APPL','CFBundleShortVersionString':version,'CFBundleVersion':build,
          'LSMinimumSystemVersion':'13.0','LSUIElement':True,'NSHighResolutionCapable':True}
    (app/'Contents/Info.plist').write_bytes(plistlib.dumps(info))
    run(['clang',*cflags,*flags,'-fobjc-arc',SRC/'prelogin.m',SRC/'prelogin_app.m',SRC/'login_ui.m',*frameworks,
         output/'login_state.o','-framework','Cocoa','-framework','ApplicationServices','-o',binary])
    run(['codesign','--force','--sign','-',app])
    run(['codesign','--verify','--strict','--verbose=2',app])
    run([binary,'--ui-self-test'])

if sys.argv[1:] in (['--client-diagnostics'], ['--client']):
    diagnostics=sys.argv[1]=='--client-diagnostics'
    output=OUT/('ui-diagnostics' if diagnostics else 'ui-confirm')
    output.mkdir(parents=True,exist_ok=True)
    run(['clang',*cflags,'-std=c11','-c',SRC/'login_state.c','-o',output/'login_state.o'])
    build_client(output,diagnostics=diagnostics)
    sys.exit(0)
if sys.argv[1:]:
    raise SystemExit('Usage: build.py [--client | --client-diagnostics]')

OUT.mkdir(exist_ok=True)
for name in ['ft9366_macos','ft9366_match']:
    run(['clang',*cflags,'-std=c11','-c',SRC/f'{name}.c','-o',OUT/f'{name}.o'])
run(['clang',*cflags,'-std=c11','-c',SRC/'login_state.c','-o',OUT/'login_state.o'])
run(['clang',*cflags,'-std=c11',SRC/'prelogin_launcher.c',OUT/'login_state.o',
     '-framework','ApplicationServices','-framework','SystemConfiguration','-framework','Security',
     '-o',OUT/'ft9366-prelogin-launcher'])
run(['codesign','--force','--sign','-','--identifier','org.local.asus.ft9366-prelogin.launcher',OUT/'ft9366-prelogin-launcher'])
run([OUT/'ft9366-prelogin-launcher','--self-test'])
run(['clang',*cflags,'-fobjc-arc',SRC/'prelogin.m',SRC/'prelogin_service.m',
     OUT/'login_state.o',
     OUT/'ft9366_macos.o',OUT/'ft9366_match.o','-lm',*frameworks,
     '-framework','IOKit','-framework','OpenDirectory','-o',OUT/'ft9366-prelogin-service'])
build_client(OUT)
run(['codesign','--force','--sign','-','--identifier','org.local.asus.ft9366-prelogin.service',OUT/'ft9366-prelogin-service'])
run(['codesign','--verify','--strict','--verbose=2',OUT/'ft9366-prelogin-service'])
print('Built and signature verified.')
run(['clang',*cflags,'-fobjc-arc',SRC/'prelogin.m',SRC/'prelogin_tests.m',
     OUT/'login_state.o',
     OUT/'ft9366_macos.o',OUT/'ft9366_match.o','-lm',*frameworks,
     '-framework','IOKit','-o',OUT/'prelogin-tests'])
run([OUT/'prelogin-tests'])
