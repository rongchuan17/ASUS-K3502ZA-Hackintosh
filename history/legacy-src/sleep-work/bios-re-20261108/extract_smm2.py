#!/usr/bin/env python3
"""extract_smm2.py — 按 FFS GUID 从 FV_MAIN 提取 SMM PE 镜像。"""
import argparse
import struct
import uefi_firmware.uefi as U

TARGETS = {
    'SleepSmi': '6298FE18-D5EF-42B7-BB0C-2953283F5704',
    'PchSmiDispatcher': 'B0D6ED53-B844-43F5-BD2F-61095264E77E',
    'StatusCodeSmm': 'DB08F6CA-3048-4CD8-9B1F-20BED33ECFE7',
    'FirmwarePerformanceSmm': '044310AB-77FD-402A-AF1A-87D4120E7329',
    'PlatformInitAdvancedSmm': 'CB73C3D9-2F01-4342-AE67-04DDE5264092',
    'PchInitSmm': 'D7B10D4E-67E6-4C74-83E9-F9AF0ACC33CC',
    'PegaSmiDxe': '628C866A-9CBB-4E00-BF85-7A9E350E0816',
    'SecSMIFlash': '3370A4BD-8C23-4565-A2A2-065FEEDE6080',
}

def guid_str(b):
    if not b or len(b) != 16: return ''
    a = struct.unpack_from('<I', b, 0)[0]
    c = struct.unpack_from('<H', b, 4)[0]
    d = struct.unpack_from('<H', b, 6)[0]
    e = b[8:16].hex().upper()
    return f"{a:08X}-{c:04X}-{d:04X}-{e[:4]}-{e[4:]}"

def collect_pe(obj):
    if isinstance(obj, U.FirmwareFileSystemSection) and obj.type == 0x10:
        if obj.data.startswith(b'MZ'):
            yield obj.data
    for child in getattr(obj, 'objects', ()):
        if not isinstance(child, U.FirmwareFile):
            yield from collect_pe(child)

def find_file(obj, target_guid):
    if isinstance(obj, U.FirmwareFile) and guid_str(obj.guid) == target_guid:
        yield from collect_pe(obj)
    for child in getattr(obj, 'objects', ()):
        yield from find_file(child, target_guid)

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('modules', metavar='MODULE', nargs='*',
                    help='可选模块: ' + ', '.join(TARGETS))
args = parser.parse_args()
selected = args.modules or ['SleepSmi', 'PchSmiDispatcher']
for name in selected:
    if name not in TARGETS:
        parser.error(f'未知模块: {name}')

data = open('pfat-FV_MAIN_WRAPPER.bin','rb').read()
fv = U.FirmwareVolume(data, name="FVMAIN")
fv.process()

for name in selected:
    guid = TARGETS[name]
    pes = set(find_file(fv, guid))
    if len(pes) != 1:
        raise SystemExit(f'{name} ({guid}): 找到 {len(pes)} 个不同的 PE 镜像，预期 1 个')
    (pe,) = pes
    fn = f'{name}.bin'
    with open(fn, 'wb') as out:
        out.write(pe)
    print(f'{name} ({guid}): 保存 {fn}，{len(pe)} 字节')
