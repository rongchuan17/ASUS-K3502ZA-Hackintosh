#!/usr/bin/env python3
"""Offline cursor-only payload decoder; standard Python, no extra packages."""
import json
import pathlib
import plistlib
import struct
import sys
import zlib


def png(path, width, height, pixels):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for c in pixels[y * width:(y + 1) * width]:
            # Preserve raw RGB and alpha. Destination channels may be premultiplied.
            rows.extend(((c >> 16) & 255, (c >> 8) & 255, c & 255, c >> 24))
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
                     chunk(b'IDAT', zlib.compress(bytes(rows))) + chunk(b'IEND', b''))


def convert(c):
    if c == 0x00ffffff:
        return 0x0f000000
    a = c >> 24
    if a in (0, 255):
        return c
    return (a << 24) | (((((c >> 16) & 255) * a) // 255) << 16) | \
        (((((c >> 8) & 255) * a) // 255) << 8) | (((c & 255) * a) // 255)


def visit(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key.startswith('asus-cursor-v8-snapshot-') and isinstance(value, bytes):
                yield key, value
            elif isinstance(value, (list, dict)):
                yield from visit(value)
    elif isinstance(node, list):
        for value in node:
            yield from visit(value)


def main():
    if len(sys.argv) != 3:
        sys.exit('Usage: python3 decode-snapshots.py framebuffer.plist output-directory')
    tree = plistlib.loads(pathlib.Path(sys.argv[1]).read_bytes())
    out = pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    count = 0
    for key, blob in visit(tree):
        if len(blob) < 512:
            raise ValueError('Short payload: ' + key)
        r = struct.unpack_from('<128I', blob)
        width, height, surface = r[2], r[3], r[5]
        if r[0] != 8 or r[119] != 1 or r[120] != 512 or not (1 <= width <= 256 and 1 <= height <= 256):
            raise ValueError('Unsupported header: ' + key)
        if surface not in (64, 128, 256) or r[121] != width * height * 4 or r[122] != surface * surface * 4:
            raise ValueError('Invalid dimensions: ' + key)
        if len(blob) != r[124] or len(blob) != 512 + r[121] + 2 * r[122]:
            raise ValueError('Payload size mismatch: ' + key)
        count += 1
        folder = out / ('%02d-seq-%d' % (count, r[1]))
        folder.mkdir(exist_ok=True)
        source = struct.unpack_from('<%dI' % (width * height), blob, 512)
        png(folder / 'source.png', width, height, source)
        expected = [convert(source[y * width + x]) if x < width and y < height else 0
                    for y in range(surface) for x in range(surface)]
        if r[110]:
            png(folder / 'expected.png', surface, surface, expected)
        for slot in range(2):
            if not r[116] & (1 << slot):
                continue
            pixels = struct.unpack_from('<%dI' % (surface * surface), blob, 512 + r[121] + slot * r[122])
            png(folder / ('buffer%d.png' % slot), surface, surface, pixels)
            if r[110]:
                differences = [0xffff00ff if a != b else 0xff000000 for a, b in zip(pixels, expected)]
                png(folder / ('difference%d.png' % slot), surface, surface, differences)
        metadata = {'key': key, 'record': list(r), 'sequence': r[1], 'source': [width, height], 'surface': surface,
                    'source_changed_after_native': r[114], 'calls_started_at_end': r[115],
                    'active_calls_at_entry': r[113], 'active_calls_at_end': r[126],
                    'buffer_changes_on_reread': list(r[117:119]), 'eligible': bool(r[110]),
                    'mismatched_pixels': list(r[100:102]),
                    'note': 'Cursor images only. A stable CPU snapshot does not verify display-engine GGTT access.'}
        (folder / 'metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
    print('Decoded %d cursor-only snapshots to %s' % (count, out))


if __name__ == '__main__':
    main()
