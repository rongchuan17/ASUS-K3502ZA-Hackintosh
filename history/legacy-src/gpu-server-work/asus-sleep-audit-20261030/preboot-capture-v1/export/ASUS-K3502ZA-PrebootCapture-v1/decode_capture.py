#!/usr/bin/env python3
"""Decode saved UEFI dmpstore files offline. Never accesses live NVRAM.

Format: edk2 ShellPkg/.../DmpStore.c AppendSingleVariableToFile.
KCData bounds follow Apple's kcdata_iter_valid/next. No symbolication here.
"""
import argparse
import hashlib
import json
import re
import struct
import uuid
import zlib
from pathlib import Path

MAX_FILE = 16 * 1024 * 1024
MAX_PAYLOAD = 2 * 1024 * 1024
BEGIN_STACKSHOT = 0x59A25807
END_KCDATA = 0xF19158ED
EXPECTED = ('failure-string', 'failure-panic', 'sleepwake-chunks',
            'panic-info', 'wake-failure', 'boot-current', 'boot-args')


class InvalidCapture(ValueError):
    pass


def parse_dump(blob):
    if len(blob) > MAX_FILE:
        raise InvalidCapture('dump exceeds size bound')
    records, offset = [], 0
    while offset < len(blob):
        start = offset
        if len(blob) - offset < 8:
            raise InvalidCapture('truncated record header')
        name_size, data_size = struct.unpack_from('<II', blob, offset)
        if name_size < 2 or name_size > 2048 or name_size % 2:
            raise InvalidCapture('invalid UTF-16 name length')
        if data_size > MAX_FILE:
            raise InvalidCapture('variable exceeds size bound')
        end = start + 8 + name_size + 16 + 4 + data_size + 4
        if end > len(blob):
            raise InvalidCapture('truncated variable record')
        raw_name = blob[start + 8:start + 8 + name_size]
        if not raw_name.endswith(b'\x00\x00'):
            raise InvalidCapture('variable name lacks terminator')
        try:
            name = raw_name[:-2].decode('utf-16-le')
        except UnicodeDecodeError as error:
            raise InvalidCapture('invalid UTF-16 variable name') from error
        if not name or '\x00' in name:
            raise InvalidCapture('empty or embedded-null variable name')
        guid_at = start + 8 + name_size
        guid = str(uuid.UUID(bytes_le=blob[guid_at:guid_at + 16])).upper()
        attributes = struct.unpack_from('<I', blob, guid_at + 16)[0]
        expected_crc = struct.unpack_from('<I', blob, end - 4)[0]
        actual_crc = zlib.crc32(blob[start:end - 4]) & 0xffffffff
        if actual_crc != expected_crc:
            raise InvalidCapture('record CRC32 mismatch')
        data = blob[guid_at + 20:end - 4]
        records.append({'name': name, 'guid': guid, 'attributes': attributes,
                        'data': data, 'offset': start, 'crc32': f'{actual_crc:08x}'})
        offset = end
    return records


def inspect_kcdata(data):
    result = {'valid_stackshot_structure': False, 'symbolicated': False}
    if len(data) < 16 or struct.unpack_from('<I', data)[0] != BEGIN_STACKSHOT:
        result['reason'] = 'not a recognized KCData stackshot buffer'
        return result
    offset, count = 0, 0
    while offset < len(data):
        if len(data) - offset < 16:
            result['reason'] = 'truncated KCData item header'
            return result
        kind, size, flags = struct.unpack_from('<IIQ', data, offset)
        end = offset + 16 + size
        if end > len(data):
            result['reason'] = 'KCData item extends beyond buffer'
            return result
        count += 1
        if kind == END_KCDATA:
            if size or any(data[end:]):
                result['reason'] = 'invalid KCData end or nonzero trailing data'
                return result
            result.update(valid_stackshot_structure=True, item_count=count,
                          trailing_zero_bytes=len(data) - end)
            return result
        offset = end
    result['reason'] = 'KCData end marker missing'
    return result


def inspect_chunks(records):
    """Never combine chunks from different GUID namespaces."""
    groups = {}
    for record in records:
        match = re.fullmatch(r'sleepwake_diags(\d{2})', record['name'], re.I)
        if match:
            groups.setdefault(record['guid'], []).append((int(match[1]), record['data']))
    results = []
    for guid, chunks in sorted(groups.items()):
        indices = sorted(i for i, _ in chunks)
        row = {'guid': guid, 'indices': indices, 'complete_gzip': False,
               'valid_stackshot_structure': False}
        results.append(row)
        if len(indices) != len(set(indices)):
            row['reason'] = 'duplicate chunk number'
            continue
        if not indices or indices[0] != 1 or indices[-1] > 8 or indices != list(range(1, indices[-1] + 1)):
            row['reason'] = 'missing chunk, invalid index, or series does not start at 01'
            continue
        ordered = [data for _, data in sorted(chunks)]
        if any(not data or len(data) > 1896 for data in ordered) or any(len(data) != 1896 for data in ordered[:-1]):
            row['reason'] = 'chunk size violates native 1896-byte splitting'
            continue
        compressed = b''.join(ordered)
        row.update(compressed_bytes=len(compressed), compressed_sha256=hashlib.sha256(compressed).hexdigest())
        if compressed.startswith(b'No stackshot data'):
            row['reason'] = 'no-stackshot placeholder, not a captured stack'
            continue
        try:
            decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
            data = decoder.decompress(compressed, MAX_PAYLOAD + 1)
            if len(data) > MAX_PAYLOAD or decoder.unconsumed_tail:
                raise InvalidCapture('decompressed stack exceeds bound')
            if not decoder.eof:
                raise InvalidCapture('gzip is truncated or lacks its trailer')
            if decoder.unused_data:
                raise InvalidCapture('extra data or additional gzip member after trailer')
        except (zlib.error, InvalidCapture) as error:
            row['reason'] = str(error)
            continue
        row.update(complete_gzip=True, decompressed_bytes=len(data),
                   decompressed_sha256=hashlib.sha256(data).hexdigest(),
                   **inspect_kcdata(data))
        row['_compressed'], row['_decompressed'] = compressed, data
    return results


def decode_directory(directory, destination):
    directory = Path(directory)
    destination = Path(destination)
    if destination.exists():
        raise InvalidCapture('output already exists; choose a new directory')
    if destination.resolve() == directory.resolve() or directory.resolve() in destination.resolve().parents:
        raise InvalidCapture('output must be outside the capture directory')
    destination.mkdir(parents=True)
    report = {'input': str(directory.resolve()), 'files': [], 'variables': [],
              'errors': [], 'note': 'Absence does not prove absence of a prior fault; firmware, OpenCore or macOS may have consumed data. No live NVRAM reads or writes.'}
    records = []
    for stem in EXPECTED:
        path = directory / (stem + '.bin')
        row = {'name': path.name, 'exists': path.is_file()}
        report['files'].append(row)
        status = directory / (stem + '.status')
        if status.is_file() and status.stat().st_size <= 8192:
            raw_status = status.read_bytes()
            encoding = 'utf-16' if raw_status.startswith((b'\xff\xfe', b'\xfe\xff')) else ('utf-16-le' if b'\x00' in raw_status else 'utf-8')
            row['shell_status_raw'] = raw_status.decode(encoding, errors='replace').strip()
        else:
            row['shell_status_raw'] = 'missing or oversized status; inspect original command log'
        if not path.is_file():
            report['errors'].append(path.name + ': output file missing; inspect its .log and .status')
            continue
        if path.stat().st_size > MAX_FILE:
            report['errors'].append(path.name + ': dump exceeds size bound')
            continue
        blob = path.read_bytes()
        row.update(bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest())
        try:
            parsed = parse_dump(blob)
            row['record_count'] = len(parsed)
            row['interpretation'] = 'zero records; check command status, not proof of successful capture' if not parsed else 'record CRCs verified'
            for record in parsed:
                record['source_file'] = path.name
            records.extend(parsed)
        except InvalidCapture as error:
            report['errors'].append(path.name + ': ' + str(error))
    seen = set()
    for index, record in enumerate(records):
        key = record['guid'], record['name'].casefold()
        if key in seen:
            report['errors'].append('duplicate variable: ' + ':'.join(key))
        seen.add(key)
        data = record['data']
        item = {k: v for k, v in record.items() if k != 'data'}
        item.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        safe_name = re.sub(r'[^A-Za-z0-9_.-]', '_', record['name'])[:80]
        filename = f'{index:03d}-{record["guid"]}-{safe_name}.raw'
        (destination / filename).write_bytes(data)
        item['raw_file'] = filename
        if record['name'].casefold() in ['sleepwakefailurestring', 'sleepwakefailurepanic', 'boot-args']:
            item['text'] = data.rstrip(b'\x00').decode('utf-8', errors='replace')
        report['variables'].append(item)
    report['sleepwake_groups'] = []
    for index, group in enumerate(inspect_chunks(records)):
        compressed, decompressed = group.pop('_compressed', None), group.pop('_decompressed', None)
        if compressed is not None:
            (destination / f'sleepwake-{index}.gz').write_bytes(compressed)
            (destination / f'sleepwake-{index}.kcdata').write_bytes(decompressed)
        report['sleepwake_groups'].append(group)
    report['script_reached_end'] = (directory / 'COMPLETE.txt').is_file()
    report['boot_args_positive_control_present'] = any(r['name'].casefold() == 'boot-args' and r['data'] for r in records)
    report['valid_stackshot_found'] = any(g.get('valid_stackshot_structure') for g in report['sleepwake_groups'])
    (destination / 'decoded.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture_directory')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    try:
        report = decode_directory(args.capture_directory, args.output)
    except (InvalidCapture, OSError) as error:
        parser.exit(2, str(error) + '\n')
    print(json.dumps({'variables': len(report['variables']), 'valid_stackshot_found': report['valid_stackshot_found'], 'errors': report['errors'], 'output': str(Path(args.output).resolve())}, ensure_ascii=False, indent=2))
    return 2 if report['errors'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
