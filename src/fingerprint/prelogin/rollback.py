#!/usr/bin/env python3
"""Remove only these added components and their opt-in system keychain item."""
import os,sys,subprocess,shutil
from pathlib import Path
if os.geteuid()!=0:sys.exit('Run with administrator authentication.')
for domain,label in [('gui/0','org.local.asus.ft9366-prelogin-agent'),('system','org.local.asus.ft9366-prelogin-service')]:
    subprocess.run(['/bin/launchctl','bootout',f'{domain}/{label}'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
# This deletes one named item; never exports or prints its password.
subprocess.run(['/usr/bin/security','delete-generic-password','-s','org.local.asus.ft9366-prelogin',
                '-a','a123456','/Library/Keychains/System.keychain'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
subprocess.run(['/usr/bin/security','delete-generic-password','-s','org.local.asus.ft9366-prelogin.v2',
                '-a','a123456','/Library/Keychains/System.keychain'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
for p in ['/Library/LaunchAgents/org.local.asus.ft9366-prelogin-agent.plist',
          '/Library/LaunchDaemons/org.local.asus.ft9366-prelogin-service.plist',
          '/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-service',
          '/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-launcher',
          '/var/run/org.local.asus.ft9366-prelogin.sock']:
    Path(p).unlink(missing_ok=True)
shutil.rmtree('/Library/Application Support/ASUSFingerprintLogin',ignore_errors=True)
print('Removed prelogin components and their system credential. Existing password and lock-screen login remain available.')
