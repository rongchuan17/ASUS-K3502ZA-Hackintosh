#!/usr/bin/env python3
"""Decode v9 cursor-only memory records; v8 images remain separately decodable."""
import importlib.util
import json
import pathlib
import plistlib
import struct
import sys


def records(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key.startswith('asus-cursor-v9-memory-') and isinstance(value, bytes):
                yield key, value
            elif isinstance(value, (list, dict)):
                yield from records(value)
    elif isinstance(node, list):
        for value in node:
            yield from records(value)


def decode(blob):
    if len(blob) < 128:
        raise ValueError('short v9 header')
    h = struct.unpack_from('<32I', blob)
    if h[:2] != (0x39564341, 9) or h[3] not in (64, 128, 256):
        raise ValueError('invalid v9 header')
    if h[19] != len(blob) or h[14] != 128 or h[15] != 128:
        raise ValueError('invalid v9 length')
    if h[12] > 128 or h[13] != 2*h[3]*h[3]*4//4096:
        raise ValueError('invalid v9 counts')
    if h[16] != h[15]+h[12]*8 or h[17] != h[16]+h[13]*48:
        raise ValueError('invalid v9 section offsets')
    if h[18] != h[3]*h[3]*4 or h[19] != h[17]+2*h[18]:
        raise ValueError('invalid backing sections')
    regs = dict(struct.iter_unpack('<II', blob[h[15]:h[16]]))
    pages = []
    for e in struct.iter_unpack('<12I', blob[h[16]:h[17]]):
        pte = e[3] | e[4]<<32
        mapped, raw = e[7] | e[8]<<32, e[9] | e[10]<<32
        valid = bool(e[11] & 1)
        pages.append(dict(slot=e[0], page=e[1], ggtt_address=hex(e[2]), read_valid=valid,
            pte=hex(pte) if valid else None,
            pte_changed=(e[3:5] != e[5:7]) if valid else None,
            present=bool(pte & 1) if valid else None,
            descriptor_segment_at_least_4k=bool(e[11] & 2),
            descriptor_mapped_address=hex(mapped), descriptor_raw_address=hex(raw),
            matches_mapped=((pte & 0x0000fffffffff000) == mapped) if valid and mapped else None,
            matches_raw=((pte & 0x0000fffffffff000) == raw) if valid and raw else None))
    cfg = regs.get(0x7017c)
    ddb = None if cfg is None else dict(start=cfg&0xfff, end_inclusive=cfg>>16&0xfff,
        blocks=(cfg>>16&0xfff)-(cfg&0xfff)+1)
    return h, dict(sequence=h[2], surface=h[3], source=[h[4],h[5]], buffer_index=h[6],
        backing_mask=h[8], backing_descriptor_available=bool(h[9]&1),
        descriptor_length=h[10]|h[11]<<32, layout_verified=bool(h[27]),
        aperture_vs_backing_mismatches=list(h[20:22]), backing_reread_changes=list(h[22:24]),
        registers={hex(k):hex(v) for k,v in regs.items()}, cursor_ddb=ddb, pages=pages,
        note='Adjacent reads are not atomic; page-table agreement does not verify display TLB contents. '
             'Physical vs mapped address differences can reflect an IOMMU. Watermarks require platform-specific interpretation.')


def main():
    if len(sys.argv) != 3:
        sys.exit('Usage: decode-memory.py framebuffer.plist output-directory')
    out=pathlib.Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
    spec=importlib.util.spec_from_file_location('v8',pathlib.Path(__file__).with_name('decode-snapshots.py'))
    v8=importlib.util.module_from_spec(spec);spec.loader.exec_module(v8)
    count=0
    for key,blob in records(plistlib.loads(pathlib.Path(sys.argv[1]).read_bytes())):
        h,data=decode(blob);folder=out/('seq-%d'%h[2]);folder.mkdir(exist_ok=True)
        data['key']=key
        (folder/'memory.json').write_text(json.dumps(data,indent=2)+'\n')
        for slot in range(2):
            if h[8] & 1<<slot:
                pixels=struct.unpack_from('<%dI'%(h[3]*h[3]),blob,h[17]+slot*h[18])
                v8.png(folder/('backing%d.png'%slot),h[3],h[3],pixels)
        print('seq',h[2],'surface',h[3],'CPU mismatch',h[20:22],
            'PTE mismatches',sum(p['matches_mapped'] is False for p in data['pages']))
        count+=1
    if not count:
        sys.exit('No v9 records: verify loaded UUID, diagnostic flag and new image callbacks.')
    print('Decoded',count,'v9 memory records')


if __name__=='__main__':
    main()
