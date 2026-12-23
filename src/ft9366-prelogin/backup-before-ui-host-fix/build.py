#!/usr/bin/env python3
"""Build the LoginWindow agent and native root credential broker."""
from pathlib import Path
import plistlib
import subprocess

BASE=Path(__file__).resolve().parent
SRC=BASE/'src'
OUT=BASE/'build'
OUT.mkdir(exist_ok=True)
APP=OUT/'ASUS指纹登录.app'
BIN=APP/'Contents/MacOS/ASUS指纹登录'
BIN.parent.mkdir(parents=True,exist_ok=True)
def run(args):
    subprocess.run([str(x) for x in args],check=True)
cflags=['-arch','x86_64','-O2','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-I',SRC]
for name in ['ft9366_macos','ft9366_match']:
    run(['clang',*cflags,'-std=c11','-c',SRC/f'{name}.c','-o',OUT/f'{name}.o'])
run(['clang',*cflags,'-std=c11','-c',SRC/'login_state.c','-o',OUT/'login_state.o'])
frameworks=['-framework','Foundation','-framework','SystemConfiguration','-framework','Security']
run(['clang',*cflags,'-std=c11',SRC/'prelogin_launcher.c',OUT/'login_state.o',
     '-framework','ApplicationServices','-framework','SystemConfiguration','-framework','Security',
     '-o',OUT/'ft9366-prelogin-launcher'])
run(['codesign','--force','--sign','-','--identifier','org.local.asus.ft9366-prelogin.launcher',OUT/'ft9366-prelogin-launcher'])
run([OUT/'ft9366-prelogin-launcher','--self-test'])
run(['clang',*cflags,'-fobjc-arc',SRC/'prelogin.m',SRC/'prelogin_service.m',
     OUT/'login_state.o',
     OUT/'ft9366_macos.o',OUT/'ft9366_match.o','-lm',*frameworks,
     '-framework','IOKit','-framework','OpenDirectory','-o',OUT/'ft9366-prelogin-service'])
info={'CFBundleIdentifier':'org.local.asus.ft9366-prelogin.app','CFBundleExecutable':'ASUS指纹登录',
      'CFBundleName':'ASUS指纹登录','CFBundleDisplayName':'ASUS指纹登录',
      'CFBundlePackageType':'APPL','CFBundleShortVersionString':'1.0.2','CFBundleVersion':'3',
      'LSMinimumSystemVersion':'13.0','LSUIElement':True,'NSHighResolutionCapable':True}
(APP/'Contents/Info.plist').write_bytes(plistlib.dumps(info))
run(['clang',*cflags,'-fobjc-arc',SRC/'prelogin.m',SRC/'prelogin_app.m',*frameworks,
     OUT/'login_state.o',
     '-framework','Cocoa','-framework','ApplicationServices','-o',BIN])
run(['codesign','--force','--sign','-','--identifier','org.local.asus.ft9366-prelogin.service',OUT/'ft9366-prelogin-service'])
run(['codesign','--force','--sign','-',APP])
for target in [OUT/'ft9366-prelogin-service',APP]:
    run(['codesign','--verify','--strict','--verbose=2',target])
print('Built and signature verified.')
run(['clang',*cflags,'-fobjc-arc',SRC/'prelogin.m',SRC/'prelogin_tests.m',
     OUT/'login_state.o',
     OUT/'ft9366_macos.o',OUT/'ft9366_match.o','-lm',*frameworks,
     '-framework','IOKit','-o',OUT/'prelogin-tests'])
run([OUT/'prelogin-tests'])
