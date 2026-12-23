#!/usr/bin/env python3
"""Prepare a reviewable payload and rollback in this workspace; no EFI writes."""
from pathlib import Path
import copy
import difflib
import hashlib
import json
import plistlib
import shutil
import subprocess

BASE=Path(__file__).resolve().parent
TARGET=Path('/Volumes/OC/EFI')
RELEASE=BASE/'release'
NAME='AsusK35FanControl.kext'

def sha(b):return hashlib.sha256(b).hexdigest()
def manifest(root):
    return {str(p.relative_to(root)):sha(p.read_bytes())
            for p in sorted(root.rglob('*')) if p.is_file()}

def main():
    preflight=json.loads(subprocess.check_output([str(BASE/'build/preflight')],text=True))
    assert preflight['dsdt_matches_candidate']
    before=manifest(TARGET)
    original=(TARGET/'OC/config.plist').read_bytes()
    baseline=plistlib.loads(original)
    assert not any(x.get('BundlePath')==NAME for x in baseline['Kernel']['Add'])
    assert not (TARGET/'OC/Kexts'/NAME).exists()
    # Refuse to overwrite a reviewed release after it has been used to install.
    assert not (BASE/'installation.json').exists(), 'An installation receipt already exists.'
    (RELEASE/'backup').mkdir(parents=True,exist_ok=True)
    (RELEASE/'payload/EFI/OC/Kexts').mkdir(parents=True,exist_ok=True)
    (RELEASE/'tools').mkdir(parents=True,exist_ok=True)
    candidate=copy.deepcopy(baseline)
    entry={'Arch':'x86_64','BundlePath':NAME,
           'Comment':'K3502ZA factory thermal preset lease; passive on boot',
           'Enabled':True,'ExecutablePath':'Contents/MacOS/AsusK35FanControl',
           'MaxKernel':'25.99.99','MinKernel':'25.0.0','PlistPath':'Contents/Info.plist'}
    candidate['Kernel']['Add'].append(entry)
    comparison=copy.deepcopy(candidate)
    comparison['Kernel']['Add'].pop()
    assert comparison==baseline
    encoded=plistlib.dumps(candidate,sort_keys=False)
    (RELEASE/'backup/config.plist').write_bytes(original)
    (RELEASE/'payload/EFI/OC/config.plist').write_bytes(encoded)
    dest=RELEASE/'payload/EFI/OC/Kexts'/NAME
    if dest.exists():shutil.rmtree(dest) # Workspace-generated payload only.
    shutil.copytree(BASE/'build'/NAME,dest)
    shutil.copy2(BASE/'build/asusfan',RELEASE/'tools/asusfan')
    shutil.copy2(BASE/'build/preflight',RELEASE/'tools/preflight')
    diff=''.join(difflib.unified_diff(original.decode().splitlines(True),encoded.decode().splitlines(True),
                                    fromfile='UMaster current config.plist',tofile='fan candidate config.plist'))
    (RELEASE/'config.diff').write_text(diff)
    (RELEASE/'efi-before-manifest.json').write_text(json.dumps(before,indent=2)+'\n')
    validation={}
    validator=BASE.parent/'asus-sleep-audit-20261030/capture-channel-audit/reference/oc-1.0.7/Utilities/ocvalidate/ocvalidate'
    for label,path in [('baseline',RELEASE/'backup/config.plist'),('candidate',RELEASE/'payload/EFI/OC/config.plist')]:
        p=subprocess.run([str(validator),str(path)],capture_output=True,text=True)
        output=p.stdout+p.stderr
        (RELEASE/f'ocvalidate-1.0.7-{label}.txt').write_text(output)
        validation[label]={'exit':p.returncode,'output':output.replace(str(path),'<CONFIG>')}
    validation['same_existing_findings']=validation['baseline']==validation['candidate']
    # Tool headers may contain elapsed timing, so compare non-timing lines too.
    clean=lambda x:[s for s in x['output'].splitlines() if 'Completed validating' not in s]
    validation['same_non_timing_findings']=clean(validation['baseline'])==clean(validation['candidate'])
    assert validation['same_non_timing_findings'], 'New ocvalidate finding; inspect before publishing.'
    assert manifest(TARGET)==before, 'Physical EFI changed during preparation.'
    release={
      'name':'ASUS-K3502ZA-FanControl-v1','status':'built-not-installed-not-hardware-validated',
      'target_partition_uuid':'44850DE5-5A93-43B2-AAC9-C455AF6047E4','target_bus':'USB',
      'baseline_config_sha256':sha(original),'candidate_config_sha256':sha(encoded),
      'kernel_add_entry':entry,'structural_config_changes':['Kernel.Add append AsusK35FanControl.kext'],
      'new_bundle_manifest':manifest(dest),'payload_manifest':manifest(RELEASE/'payload/EFI'),
      'efi_before_file_count':len(before),'physical_efi_unchanged':True,
      'preflight':preflight,'ocvalidate_1_0_7':validation,
      'qualification':'Policy/fault tests and signatures passed. Runtime and fan response not tested.'}
    (RELEASE/'release.json').write_text(json.dumps(release,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:release[k] for k in ('name','status','efi_before_file_count','physical_efi_unchanged','structural_config_changes')},ensure_ascii=False,indent=2))
    print('ocvalidate 1.0.7 baseline/candidate findings match; this is not a full version-matched validation.')

if __name__=='__main__':main()
