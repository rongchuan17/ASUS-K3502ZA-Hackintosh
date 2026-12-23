"""Exercise the real scoped transaction code against disposable fake EFI trees."""
from pathlib import Path
import importlib.util
import json
import os
import plistlib
import sys
import tempfile
from unittest.mock import patch

BASE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('fan_manage',BASE/'manage.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def setup(root):
    m.BASE=root;m.RELEASE=root/'release';m.VOLUME=root/'volume';m.EFI=m.VOLUME/'EFI'
    (m.EFI/'OC/Kexts/NootedGreen.kext').mkdir(parents=True)
    (m.EFI/'OC/Kexts/NootedGreen.kext/known-good').write_bytes(b'preserve GPU fix')
    (m.EFI/'OC/config.plist').write_bytes(plistlib.dumps({'Kernel':{'Add':[]},'Unrelated':True}))
    before=m.manifest(m.EFI)
    p=m.RELEASE/'payload/EFI/OC/Kexts'/m.NAME
    p.mkdir(parents=True);(p/'candidate').write_bytes(b'new fan driver fixture')
    candidate=plistlib.dumps({'Kernel':{'Add':[{'BundlePath':m.NAME}]},'Unrelated':True})
    (m.RELEASE/'payload/EFI/OC/config.plist').write_bytes(candidate)
    (m.RELEASE/'backup').mkdir();(m.RELEASE/'backup/config.plist').write_bytes((m.EFI/'OC/config.plist').read_bytes())
    (m.RELEASE/'tools').mkdir();tool=m.RELEASE/'tools/preflight';tool.write_text('#!/bin/sh\nexit 0\n');tool.chmod(0o755)
    release={'baseline_config_sha256':before['OC/config.plist'],'candidate_config_sha256':m.sha(candidate),
             'new_bundle_manifest':m.manifest(p),'payload_manifest':m.manifest(m.RELEASE/'payload/EFI')}
    (m.RELEASE/'release.json').write_text(json.dumps(release))
    (m.RELEASE/'efi-before-manifest.json').write_text(json.dumps(before))
    return before

def run(mode):
    with patch.object(sys,'argv',['manage.py',mode]),patch.object(m,'identity',return_value={'DiskUUID':'fixture'}):m.main()

def refused(mode):
    try:run(mode)
    except RuntimeError:return
    raise AssertionError('Expected refusal')

cases=0
with tempfile.TemporaryDirectory(prefix='asusfan-transaction-') as directory:
    parent=Path(directory)
    before=setup(parent/'normal');run('check');assert m.manifest(m.EFI)==before;cases+=1
    run('install');assert m.manifest(m.EFI)!=before
    assert (m.EFI/'OC/Kexts/NootedGreen.kext/known-good').read_bytes()==b'preserve GPU fix';cases+=1
    run('rollback');assert m.manifest(m.EFI)==before;cases+=1
    before=setup(parent/'efi-drift');(m.EFI/'foreign').write_text('user change');snapshot=m.manifest(m.EFI)
    refused('install');assert m.manifest(m.EFI)==snapshot;cases+=1
    before=setup(parent/'payload-drift');(m.RELEASE/'payload/EFI/OC/config.plist').write_text('tampered')
    refused('install');assert m.manifest(m.EFI)==before;cases+=1
    before=setup(parent/'rollback-drift');run('install');(m.EFI/'OC/Kexts'/m.NAME/'user-change').write_text('preserve')
    snapshot=m.manifest(m.EFI);refused('rollback');assert m.manifest(m.EFI)==snapshot;cases+=1
    before=setup(parent/'copy-failure')
    with patch.object(m.shutil,'copytree',side_effect=OSError('injected copy failure')):
        try:run('install')
        except OSError:pass
        else:raise AssertionError('Expected copy failure')
    assert m.manifest(m.EFI)==before;cases+=1
    before=setup(parent/'write-failure')
    with patch.object(m,'atomic',side_effect=OSError('injected config write failure')):
        try:run('install')
        except OSError:pass
        else:raise AssertionError('Expected write failure')
    assert m.manifest(m.EFI)==before;cases+=1
print(f'{cases} EFI transaction and refusal scenarios passed; only disposable fixtures were written')
