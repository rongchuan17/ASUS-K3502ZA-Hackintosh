"""Restore just the two diagnostic changes; preserve later unrelated EFI files."""
from pathlib import Path
import json
import plistlib
import subprocess
from importlib.util import spec_from_file_location, module_from_spec

root=Path(__file__).resolve().parent
spec=spec_from_file_location('deployment_tools',root/'deploy-timeout.py')
m=module_from_spec(spec);spec.loader.exec_module(m)

def main():
    result=json.loads((root/'deployment.json').read_text())
    plan=json.loads((Path(result['deployment'])/'plan.json').read_text())
    volume=plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil','info','-plist','/Volumes/OC']))
    assert volume['MountPoint']=='/Volumes/OC' and volume['DiskUUID']==plan['volume_uuid']
    efi=Path(plan['efi_root']);backup=Path(plan['backup'])
    assert m.manifest(backup)==plan['before_manifest'], 'Backup verification failed'
    before=m.manifest(efi)
    for relative in result['changed_files']:
        assert before[relative]==result['after_manifest'][relative], 'Target changed after diagnostic deployment; stop'
    expected=dict(before)
    for relative in result['changed_files']:
        m.replace(backup/relative,efi/relative)
        expected[relative]=plan['before_manifest'][relative]
    assert m.manifest(efi)==expected
    subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',str(efi/'OC/Kexts/NootedGreen.kext')],check=True)
    print('Restored prior v9 binary and configuration; unrelated EFI files preserved. No reboot performed.')

if __name__=='__main__':main()
