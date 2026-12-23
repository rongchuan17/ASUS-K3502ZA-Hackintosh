import struct
import unittest
import zlib
from pathlib import Path
from decode_result import REPORT, decode

FIXTURE = Path("/private/tmp/asus-qual-mock-only.bin")
IDENTITY = "01020304-0506-0708-090a-0b0c0d0e0f10"


class Decoder(unittest.TestCase):
    def test_c_encoded_fixture(self):
        result = decode(FIXTURE.read_bytes(), IDENTITY)
        self.assertEqual(result["outcome"], "readback_match")
        self.assertFalse(result["normal_restart_route_confirmed"])
        self.assertFalse(result["failure_reset_retention_verified"])

    def test_every_byte_truncation(self):
        data = FIXTURE.read_bytes()
        for n in range(len(data)):
            with self.assertRaises(ValueError):
                decode(data[:n], IDENTITY)

    def test_every_byte_single_bit_corruption(self):
        data = FIXTURE.read_bytes()
        for n in range(len(data)):
            bad = bytearray(data)
            bad[n] ^= 1
            with self.assertRaises(ValueError):
                decode(bytes(bad), IDENTITY)

    def test_wrong_case_and_resealed_contradictory_flags(self):
        data = FIXTURE.read_bytes()
        with self.assertRaises(ValueError):
            decode(data, "11111111-1111-4111-8111-111111111111")
        fields = list(REPORT.unpack(data))
        fields[6] = 0  # outcome still claims match, but no reads/claim/free happened
        bad = bytearray(REPORT.pack(*fields))
        crc = zlib.crc32(bad[:-8])
        struct.pack_into("<II", bad, len(bad) - 8, crc, crc ^ 0xFFFFFFFF)
        with self.assertRaises(ValueError):
            decode(bytes(bad), IDENTITY)


if __name__ == "__main__":
    unittest.main(verbosity=2)
