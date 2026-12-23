"""Fault models for the reused-buffer counterexample and v2 trust boundaries."""
import json
import unittest
import uuid
from journal import HEADER_SIZE, RECORD_SIZE, Identity, decode, header, record

A = Identity("11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222", "33333333-3333-4333-8333-333333333333")


def changed(identity, field):
    values = identity.__dict__.copy()
    values[field] = str(uuid.UUID(int=7))
    return Identity(**values)


def stream(identity, branch=5, state=3):
    stages = (1, 2, 3, 4, branch, 6)
    return [record(identity, i, s, state if i >= 4 else None) for i, s in enumerate(stages, 1)]


class Faults(unittest.TestCase):
    def test_valid_branches(self):
        for branch, state in ((5, 3), (7, 3), (8, 0)):
            self.assertEqual(len(decode(header(A, 6) + b"".join(stream(A, branch, state)), A)["records"]), 6)

    def test_new_header_and_armed_reject_old_tail(self):
        for field in ("case", "boot", "generation"):
            new = changed(A, field)
            image = header(new, 6) + record(new, 1, 1) + b"".join(stream(A)[1:])
            result = decode(image, new)
            self.assertEqual(len(result["records"]), 1)
            self.assertEqual(result["stop_reason"], "record_identity_mismatch")

    def test_complete_old_image_rejected(self):
        for field in ("case", "boot", "generation"):
            with self.assertRaises(ValueError):
                decode(header(A, 6) + b"".join(stream(A)), changed(A, field))

    def test_record_corruption_and_truncation_stop_at_prefix(self):
        first, second = stream(A)[:2]
        for offset in range(RECORD_SIZE):
            for bit in range(8):
                bad = bytearray(second)
                bad[offset] ^= 1 << bit
                self.assertEqual(len(decode(header(A, 3) + first + bad + stream(A)[2], A)["records"]), 1)
            self.assertEqual(len(decode(header(A, 2) + first + second[:offset], A)["records"]), 1)

    def test_header_corruption_and_truncation(self):
        h = header(A, 6)
        for offset in range(HEADER_SIZE):
            for bit in range(8):
                bad = bytearray(h)
                bad[offset] ^= 1 << bit
                with self.assertRaises(ValueError):
                    decode(bytes(bad), A)
            with self.assertRaises(ValueError):
                decode(h[:offset], A)

    def test_gaps_duplicates_and_illegal_branch(self):
        first = record(A, 1, 1)
        for tail in (record(A, 99, 2), first, record(A, 2, 6, 3)):
            self.assertEqual(len(decode(header(A, 2) + first + tail, A)["records"]), 1)
        prefix = header(A, 5) + b"".join(stream(A, 8, 0)[:4])
        self.assertEqual(len(decode(prefix + record(A, 5, 5, 0), A)["records"]), 4)

    def test_bounds_and_empty_arena(self):
        with self.assertRaises(ValueError):
            decode(header(A, 1) + record(A, 1, 1) + bytes(RECORD_SIZE), A)
        self.assertEqual(decode(header(A, 2) + bytes(2 * RECORD_SIZE), A)["records"], [])


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Faults)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    print(json.dumps({"unittest_cases": result.testsRun, "passed": True,
                      "physical_backend": False, "retention_verified": False}))
