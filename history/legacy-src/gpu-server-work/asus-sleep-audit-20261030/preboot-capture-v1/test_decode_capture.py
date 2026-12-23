"""Offline adversarial fixtures; no firmware, kernel, power or live NVRAM access."""
import gzip
import struct
import unittest
import uuid
import zlib
import tempfile
from pathlib import Path
from decode_capture import parse_dump, inspect_chunks, inspect_kcdata, decode_directory, EXPECTED, InvalidCapture

GUID = '7C436110-AB2A-4BBB-A880-FE41995C9F82'


def variable(name, payload, guid=GUID):
    name = (name + '\0').encode('utf-16-le')
    blob = struct.pack('<II', len(name), len(payload)) + name
    blob += uuid.UUID(guid).bytes_le + struct.pack('<I', 7) + payload
    return blob + struct.pack('<I', zlib.crc32(blob) & 0xffffffff)


def kcdata(payload=b''):
    return struct.pack('<IIQ', 0x59A25807, 0, 0) + struct.pack('<IIQ', 0x1234, len(payload), 0) + payload + struct.pack('<IIQ', 0xF19158ED, 0, 0)


def chunks(blob, guid=GUID):
    return [{'guid': guid, 'name': f'sleepwake_diags{n // 1896 + 1:02d}', 'data': blob[n:n+1896]} for n in range(0, len(blob), 1896)]


class CaptureTests(unittest.TestCase):
    def test_guid_endianness_and_multiple_records(self):
        rows = parse_dump(variable('SleepWakeFailureString', b'failure\0') + variable('sleepwake_diags01', b'123'))
        self.assertEqual(rows[0]['guid'], GUID)
        self.assertEqual(rows[0]['data'], b'failure\0')
        self.assertEqual(len(rows), 2)

    def test_corruption_detected_by_crc(self):
        blob = bytearray(variable('sleepwake_diags01', b'data'))
        blob[-5] ^= 1
        with self.assertRaisesRegex(InvalidCapture, 'CRC32'):
            parse_dump(bytes(blob))

    def test_truncation_and_impossible_lengths(self):
        for blob in [b'x', variable('test', b'data')[:-1], struct.pack('<II', 0xffffffff, 4), struct.pack('<II', 3, 1)]:
            with self.subTest(blob=blob[:8]):
                with self.assertRaises(InvalidCapture):
                    parse_dump(blob)

    def test_zero_records_not_invented(self):
        self.assertEqual(parse_dump(b''), [])
        self.assertEqual(inspect_chunks([]), [])

    def test_multichunk_stackshot_structure(self):
        # Deterministic incompressible-ish fixture to exercise chunk boundaries.
        import random
        data = kcdata(random.Random(14).randbytes(5000))
        rows = chunks(gzip.compress(data, mtime=0))
        self.assertGreater(len(rows), 1)
        result = inspect_chunks(rows)[0]
        self.assertTrue(result['complete_gzip'])
        self.assertTrue(result['valid_stackshot_structure'])
        self.assertEqual(result['_decompressed'], data)

    def test_missing_and_duplicate_chunks(self):
        row = {'guid': GUID, 'name': 'sleepwake_diags02', 'data': b'x'}
        self.assertIn('missing', inspect_chunks([row])[0]['reason'])
        row['name'] = 'sleepwake_diags01'
        self.assertIn('duplicate', inspect_chunks([row, row])[0]['reason'])

    def test_guid_series_never_combined(self):
        blob = gzip.compress(kcdata(), mtime=0)
        other = '00000000-0000-0000-0000-000000000001'
        rows = [{'guid': GUID, 'name': 'sleepwake_diags01', 'data': blob[:10]}, {'guid': other, 'name': 'sleepwake_diags02', 'data': blob[10:]}]
        result = inspect_chunks(rows)
        self.assertEqual(len(result), 2)
        self.assertFalse(any(row['complete_gzip'] for row in result))

    def test_placeholder_is_not_a_stack(self):
        result = inspect_chunks(chunks(b'No stackshot data\n\0\0'))[0]
        self.assertFalse(result['valid_stackshot_structure'])
        self.assertIn('placeholder', result['reason'])

    def test_truncated_and_extra_gzip(self):
        blob = gzip.compress(kcdata(), mtime=0)
        for bad in [blob[:-3], blob + b'junk', blob + blob]:
            self.assertFalse(inspect_chunks(chunks(bad))[0]['complete_gzip'])

    def test_decompression_bomb_rejected(self):
        result = inspect_chunks(chunks(gzip.compress(b'x' * (2 * 1024 * 1024 + 1), mtime=0)))[0]
        self.assertFalse(result['complete_gzip'])
        self.assertIn('bound', result['reason'])

    def test_kcdata_missing_end_and_bad_size(self):
        self.assertFalse(inspect_kcdata(kcdata()[:-16])['valid_stackshot_structure'])
        bad = struct.pack('<IIQ', 0x59A25807, 0xffffffff, 0)
        self.assertFalse(inspect_kcdata(bad)['valid_stackshot_structure'])
        self.assertFalse(inspect_kcdata(kcdata() + b'bad')['valid_stackshot_structure'])

    def test_empty_firmware_export_is_not_invented_success(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'capture'
            source.mkdir()
            for stem in EXPECTED:
                (source / (stem + '.bin')).write_bytes(b'')
                (source / (stem + '.status')).write_text('0xE\n', encoding='utf-16')
            (source / 'COMPLETE.txt').write_text('commands attempted')
            before = {p.name: p.read_bytes() for p in source.iterdir()}
            report = decode_directory(source, Path(temp) / 'decoded')
            self.assertFalse(report['valid_stackshot_found'])
            self.assertEqual(report['variables'], [])
            self.assertTrue(report['script_reached_end'])
            self.assertEqual(report['files'][0]['shell_status_raw'], '0xE')
            self.assertEqual(before, {p.name: p.read_bytes() for p in source.iterdir()})
            with self.assertRaisesRegex(InvalidCapture, 'already exists'):
                decode_directory(source, Path(temp) / 'decoded')

    def test_missing_exports_and_output_inside_input_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'capture'
            source.mkdir()
            with self.assertRaisesRegex(InvalidCapture, 'outside'):
                decode_directory(source, source / 'decoded')
            report = decode_directory(source, Path(temp) / 'decoded')
            self.assertEqual(len(report['errors']), len(EXPECTED))
            self.assertFalse(report['script_reached_end'])


if __name__ == '__main__':
    unittest.main()
