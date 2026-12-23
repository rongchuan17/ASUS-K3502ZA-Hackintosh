#!/usr/bin/env python3
"""task1_extract_all.py — 从 BIOS 胶囊穷举提取全部 PE32/TE 模块（任务 1 第 1 步）。

方法:
  1. 优先复用既有的 pfat-*.bin（AMI PFAT/BIOS Guard 剥离后的区域）；缺失时现场解析 K3502ZAAS.312 的 PFAT;
  2. 每个区域整体尝试 uefi_firmware 解析，同时对区域内每一处合法 _FVH 头独立解析;
  3. 解析树递归遍历: 收集 PE32 (MZ+PE\\0\\0) 与 TE (VZ) 裸块; 含 _FVH 的裸块递归解析（覆盖压缩/嵌套 FV）;
  4. SHA-256 去重;
输出: task1-modules/<sha256 前 16>.bin + task1-modules/manifest.txt

纯只读: 不修改任何既有文件。
"""
import glob
import hashlib
import os
import struct
import sys

import uefi_firmware.uefi as U

ALL = ('objects', 'sections', 'subsections', 'parsed_objects', 'raw_blobs')


def guid_str(b):
    if not b or len(b) != 16:
        return ''
    a = struct.unpack_from('<I', b, 0)[0]
    c = struct.unpack_from('<H', b, 4)[0]
    d = struct.unpack_from('<H', b, 6)[0]
    e = b[8:16].hex().upper()
    return f"{a:08X}-{c:04X}-{d:04X}-{e[:4]}-{e[4:]}"


def is_pe32(d):
    return (isinstance(d, (bytes, bytearray)) and len(d) > 0x40
            and d[:2] == b'MZ' and b'PE\0\0' in d[:0x200])


def is_te(d):
    if not (isinstance(d, (bytes, bytearray)) and len(d) > 0x28 and d[:2] == b'VZ'):
        return False
    stripped = struct.unpack_from('<H', d, 6)[0]
    return 0x1C <= stripped <= len(d)


def is_pe_or_te(d):
    return is_pe32(d) or is_te(d)


class Collector:
    """遍历解析树: 收集 PE32/TE 与嵌套 FV 裸块。"""

    def __init__(self):
        self.modules = []   # (file_guid, ui_name, blob, kind, source)
        self.nested_fvs = []  # blobs 含 _FVH，等待递归解析

    def collect_file(self, obj, file_guid):
        """某个 FirmwareFile 直属的 UI 名 + PE32/TE，不进入嵌套 FirmwareFile。"""
        name = None
        pes = []

        def scan(o):
            nonlocal name
            t = type(o).__name__
            if t == 'FirmwareFile':
                return
            n = getattr(o, 'name', None)
            if n and isinstance(n, str) and n.strip():
                name = n.strip()
            d = getattr(o, 'data', None)
            if is_pe_or_te(d):
                pes.append(d)
            for a in ALL:
                for k in (getattr(o, a, None) or []):
                    if isinstance(k, (bytes, bytearray)):
                        if is_pe_or_te(k):
                            pes.append(k)
                    elif k is not None and not isinstance(k, list):
                        scan(k)

        # 从直属子节点开始，避免 FirmwareFile 守卫直接返回
        for a in ALL:
            for k in (getattr(obj, a, None) or []):
                if isinstance(k, (bytes, bytearray)):
                    if is_pe_or_te(k):
                        pes.append(k)
                elif k is not None and not isinstance(k, list):
                    scan(k)
        return name, pes

    def _grab(self, d, file_guid, source):
        if is_pe_or_te(d):
            kind = 'TE' if is_te(d) else 'PE32'
            self.modules.append((file_guid, '', d, kind, source))
        elif isinstance(d, (bytes, bytearray)) and b'_FVH' in d:
            self.nested_fvs.append(d)

    def walk(self, obj, file_guid, source):
        t = type(obj).__name__
        if t == 'FirmwareFile':
            fg = guid_str(getattr(obj, 'guid', None))
            if fg:
                file_guid = fg
            name, pes = self.collect_file(obj, file_guid)
            for pe in pes:
                kind = 'TE' if is_te(pe) else 'PE32'
                self.modules.append((file_guid, name or '', pe, kind, source))
        self._grab(getattr(obj, 'data', None), file_guid, source)
        for a in ALL:
            for k in (getattr(obj, a, None) or []):
                if isinstance(k, (bytes, bytearray)):
                    self._grab(k, file_guid, source)
                elif k is not None and not isinstance(k, list):
                    self.walk(k, file_guid, source)


def fv_candidates(data):
    """返回区域中所有合法 _FVH 头的起始偏移（含 0 表示整体）。"""
    cands = [0]
    off = 0
    while True:
        i = data.find(b'_FVH', off)
        if i < 0:
            break
        if i >= 0x28 and data[i - 0x28:i - 0x28 + 16] == b'\x00' * 16:
            fvlen = struct.unpack_from('<Q', data, i - 0x28 + 0x20)[0]
            if 0x48 <= fvlen <= len(data) - (i - 0x28):
                cands.append(i - 0x28)
        off = i + 1
    return cands


def parse_fv_blob(blob, source, collector, visited):
    key = hashlib.sha256(blob).hexdigest()
    if key in visited:
        return
    visited.add(key)
    # 1) 整体解析（FV 头以 16 字节零向量开头，_FVH 在偏移 0x28）
    if len(blob) > 0x30 and blob[0x28:0x2C] == b'_FVH':
        try:
            fv = U.FirmwareVolume(blob, name=source)
            fv.process()
            collector.walk(fv, '', source)
        except Exception:
            pass
    # 2) 逐处 _FVH 解析（嵌套在压缩区之外的原始 FV 片段）
    for base in fv_candidates(blob):
        if base == 0:
            continue
        seg = blob[base:]
        fvlen = struct.unpack_from('<Q', seg, 0x20)[0]
        try:
            fv = U.FirmwareVolume(seg[:fvlen], name=source)
            fv.process()
            collector.walk(fv, '', source)
        except Exception:
            pass


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    outdir = os.path.join(here, 'task1-modules')
    os.makedirs(outdir, exist_ok=True)

    collector = Collector()
    visited = set()

    # 输入 1: 既有 pfat-*.bin
    inputs = []
    for fn in sorted(glob.glob(os.path.join(here, 'pfat-*.bin'))):
        inputs.append((os.path.basename(fn), open(fn, 'rb').read()))
    # 输入 2: 原始胶囊（覆盖未被 PFAT 命名的区域）
    cap = os.path.join(here, 'K3502ZAAS.312')
    cap_data = open(cap, 'rb').read()
    inputs.append(('K3502ZAAS.312(whole)', cap_data))
    # 输入 3: 胶囊中每处合法 _FVH 的切片
    for base in fv_candidates(cap_data):
        if base == 0:
            continue
        seg = cap_data[base:]
        fvlen = struct.unpack_from('<Q', seg, 0x20)[0]
        inputs.append((f'capsule@0x{base:X}', seg[:fvlen]))

    for src, data in inputs:
        parse_fv_blob(data, src, collector, visited)

    # 递归处理嵌套 FV
    depth = 0
    while collector.nested_fvs and depth < 8:
        depth += 1
        batch, collector.nested_fvs = collector.nested_fvs, []
        for blob in batch:
            parse_fv_blob(blob, f'nested-L{depth}', collector, visited)

    # 去重 + 落盘
    by_hash = {}
    for file_guid, ui_name, blob, kind, source in collector.modules:
        h = hashlib.sha256(blob).hexdigest()
        if h not in by_hash:
            by_hash[h] = (file_guid, ui_name, blob, kind, source)
        else:
            # 合并来源与 UI 名信息
            fg0, nm0, _, k0, s0 = by_hash[h]
            by_hash[h] = (fg0 or file_guid, nm0 or ui_name, blob, k0,
                          s0 if s0 == source else f'{s0},{source}')

    manifest = []
    for h, (fg, nm, blob, kind, source) in sorted(by_hash.items()):
        fn = f'{h[:16]}.bin'
        with open(os.path.join(outdir, fn), 'wb') as out:
            out.write(blob)
        machine = machine_of(blob, kind)
        manifest.append(f'{h}\t{len(blob)}\t{kind}\t{machine or "-"}\t{fg}\t{nm}\t{source}\t{fn}')

    with open(os.path.join(outdir, 'manifest.txt'), 'w') as mf:
        mf.write('# sha256\tsize\tkind\tmachine\tfile_guid\tui_name\tsource\tfile\n')
        mf.write('\n'.join(manifest) + '\n')

    kinds = {}
    for row in manifest:
        k = row.split('\t')[2]
        kinds[k] = kinds.get(k, 0) + 1
    print(f'共提取 {len(manifest)} 个不同模块: {kinds}')
    print(f'清单: {os.path.join(outdir, "manifest.txt")}')


def machine_of(blob, kind):
    if kind == 'PE32':
        try:
            e_lfanew = struct.unpack_from('<I', blob, 0x3C)[0]
            return struct.unpack_from('<H', blob, e_lfanew + 4)[0]
        except Exception:
            return None
    try:
        return struct.unpack_from('<H', blob, 2)[0]
    except Exception:
        return None


if __name__ == '__main__':
    main()
