"""Exact UUID and file-backed VM reads; copied unchanged from qualified native verifier."""
from pathlib import Path
import struct
import uuid

class Image:
    def __init__(self, path, expected):
        self.path = path
        self.data = path.read_bytes()
        assert struct.unpack_from('<I', self.data)[0] == 0xfeedfacf
        self.segments = []
        at = 32
        uuids = []
        for _ in range(struct.unpack_from('<I', self.data, 16)[0]):
            c, n = struct.unpack_from('<II', self.data, at)
            assert n >= 8 and at+n <= len(self.data)
            if c == 0x19:
                self.segments.append(struct.unpack_from('<4Q', self.data, at+24))
            elif c == 0x1b:
                uuids.append(str(uuid.UUID(bytes=self.data[at+8:at+24])).upper())
            at += n
        assert uuids == [expected]
        self.uuid = expected

    def read(self, va, n):
        matches = [s for s in self.segments if s[0] <= va and va+n <= s[0]+s[3]]
        assert len(matches) == 1
        vm, _, off, _ = matches[0]
        return self.data[off+va-vm:off+va-vm+n]

    def call(self, va, target):
        data = self.read(va, 5)
        assert data[0] == 0xe8 and va+5+struct.unpack_from('<i', data, 1)[0] == target
        return {'site': hex(va), 'target': hex(target), 'bytes': data.hex(), 'passed': True}
