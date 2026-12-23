#!/usr/bin/env python3
"""安装或回退本次 ASUS 定制升级；不重启、不测试睡眠。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import plistlib

HERE = Path(__file__).resolve().parent
REPO = HERE.parent / 'asus-upgrade-latest'
EFI = Path('/Volumes/OC/EFI')
RECORD = HERE / 'installation.json'


def manifest(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def copy_bytes(source, dest, fat=False):
    dest.mkdir()
    for p in sorted(source.rglob('*')):
        d = dest / p.relative_to(source)
        if p.is_symlink():
            d.symlink_to(os.readlink(p))
        elif p.is_dir():
            d.mkdir(exist_ok=True)
        else:
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, d)
            if not fat:
                d.chmod(0o755 if 'MacOS' in p.parts else 0o644)
    assert manifest(source) == manifest(dest), '暂存文件校验失败'


def save(data):
    RECORD.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    if os.geteuid() == 0:
        owner = HERE.stat()
        os.chown(RECORD, owner.st_uid, owner.st_gid)


def run(mode):
    assert os.geteuid() == 0, '请在本机终端使用 sudo 执行；不要发送密码。'
    plan = json.loads((HERE / 'install-plan.json').read_text())
    disk = plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil','info','-plist',str(EFI.parent)]))
    assert disk['DiskUUID']==plan['partition_uuid'], 'U盘EFI分区身份不符，停止。'
    assert disk.get('MountPoint')==str(EFI.parent), 'OC挂载位置不符，停止。'
    assert disk.get('WritableVolume') is True, 'OC不是读写挂载，停止。'
    assert EFI.exists(), 'EFI不存在，停止。'
    current = manifest(EFI)
    baseline = json.loads((HERE / 'backup-usb/efi-manifest.json').read_text())
    prefix = 'OC/Kexts/NootedGreen.kext/'
    previous = json.loads(RECORD.read_text()) if mode == 'restore' else None
    known_archives = previous['previous_directories'] if previous else []

    def protected(m):
        # 只排除本工具记录的回退目录；其余 EFI 文件仍逐字节校验。
        prefixes = [prefix]
        for archive in known_archives:
            try:
                prefixes.append(str(Path(archive).relative_to(EFI)) + '/')
            except ValueError:
                pass
        return {k: v for k, v in m.items() if not any(k.startswith(p) for p in prefixes)}
    assert protected(current) == protected(baseline), '其他 EFI 配置有变化，停止操作。'
    assert manifest(Path('/Library/Extensions')) == plan['extensions_before'], '扩展目录已改变，停止操作。'
    assert manifest(Path('/Library/GPUBundles/AppleIntelGraphicsShared.bundle')) == plan['shared_before']
    for path, expected in plan['preserved_trees'].items():
        assert manifest(Path(path)) == expected, '应保留的图形组件已变化。'
    if mode == 'install':
        assert not RECORD.exists(), '已有操作记录，请先核对。'
        assert current == baseline, 'EFI 与备份不一致，停止安装。'
        for item in plan['targets']:
            assert manifest(Path(item['dest'])) == item['old'], '目标文件已变化。'
            assert manifest(Path(item['source'])) == item['new'], '候选文件已变化。'
    else:
        assert previous['state'] == 'installed-awaiting-reboot', '当前状态不允许自动回退。'
        for item in plan['targets']:
            assert manifest(Path(item['dest'])) == item['new'], '安装后目标被修改，请先人工核对。'
            assert manifest(Path(item['backup'])) == item['old'], '回退副本校验失败。'
    print('校验通过，开始' + ('安装' if mode == 'install' else '回退') + '。', flush=True)
    token = str(time.time_ns())
    staged, swapped = [], []
    try:
        # 所有目标先暂存并校验，再依次切换；失败会恢复原目录。
        for item in plan['targets']:
            dest = Path(item['dest'])
            if mode == 'restore' and not item['existed_before']:
                staged.append(None)
                continue
            source = Path(item['source'] if mode == 'install' else item['backup'])
            stage = dest.with_name('.asus-stage-' + token + '-' + dest.name)
            copy_bytes(source, stage, fat=str(dest).startswith('/Volumes/OC/'))
            staged.append(stage)
            if not str(dest).startswith('/Volumes/OC/'):
                subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', str(stage)], check=True)
        for item, stage in zip(plan['targets'], staged):
            dest = Path(item['dest'])
            keep = dest.with_name('.asus-previous-' + token + '-' + dest.name)
            if dest.exists():
                dest.rename(keep)
                known_archives.append(str(keep))
            else:
                keep=None
            swapped.append((dest, keep))
            if stage is not None:
                stage.rename(dest)
            expected = item['new'] if mode == 'install' else item['old']
            assert manifest(dest) == expected, '安装后的文件校验失败。'
        assert protected(manifest(EFI)) == protected(baseline)
        assert manifest(Path('/Library/Extensions')) == plan['extensions_before']
        for path, expected in plan['preserved_trees'].items():
            assert manifest(Path(path)) == expected
        save({'state': 'installed-awaiting-reboot' if mode == 'install' else 'restored-awaiting-reboot',
              'time': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
              'upstream_commit': plan['upstream_commit'],
              'previous_directories': known_archives,
              'config_unchanged': True, 'extensions_unchanged': True,
              'sleep_test_performed': False, 'reboot_performed': False})
    except BaseException:
        for dest, keep in reversed(swapped):
            if dest.exists():
                shutil.rmtree(dest)
            if keep is not None: keep.rename(dest)
        for stage in staged:
            if stage is not None and stage.exists():
                shutil.rmtree(stage)
        raise
    print('完成。配置保持不变，未重启、未执行睡眠。请保存工作后手动重启。', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--install', action='store_true')
    group.add_argument('--restore', action='store_true')
    args = parser.parse_args()
    run('install' if args.install else 'restore')
