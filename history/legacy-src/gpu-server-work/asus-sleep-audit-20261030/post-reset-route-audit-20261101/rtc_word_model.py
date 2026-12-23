"""OFFLINE ONLY: candidate scalar transport format, not a kext or a hardware writer.

Models the two native argument-to-register branches, not cache/epoch/lock behavior.
The native phase=0 branch may omit groups already equal in its cached view.
No function here accesses RTC, NVRAM, power, a physical address or kernel memory.
"""
import binascii
import hashlib
import itertools
import json
from pathlib import Path
import uuid


def tag(identity):
    values = [uuid.UUID(identity[key]).bytes for key in ('case_uuid', 'boot_uuid', 'generation_uuid')]
    return hashlib.sha256(b'ASUS-RTCState-offline-v1\0' + b''.join(values)).digest()[:4]


def encode(identity, state, event=1):
    if not 0 <= state <= 3 or event not in (1, 63):
        raise ValueError('unsupported state/event')
    body = tag(identity) + bytes([(event << 2) | state])
    crc = binascii.crc_hqx(body + b'\x1f', 0xffff)
    return body + crc.to_bytes(2, 'big') + b'\x1f'


def decode(data, identity):
    if len(data) != 8 or data[:4] != tag(identity) or data[7] != 31:
        raise ValueError('identity/phase mismatch')
    if binascii.crc_hqx(data[:5] + data[7:], 0xffff) != int.from_bytes(data[5:7], 'big'):
        raise ValueError('CRC mismatch')
    event, state = data[4] >> 2, data[4] & 3
    if event not in (1, 63):
        raise ValueError('event mismatch')
    return {'event': 'target_call_payload' if event == 1 else 'ordinary_context_qualification_only',
            'state': state, 'native_phase_byte': 31,
            'rtc_return_proved': False, 'hardware_sleep_proved': False}


def native_write_plan(a, b, phase):
    if phase:
        return [(0xb7, phase & 255)]
    return list(zip(range(0xb0, 0xb8), b.to_bytes(4, 'big') + a.to_bytes(4, 'big')))


def check():
    identity = {'case_uuid': '8b5f5c8b-b2db-4e35-b647-3e274b4e0331',
                'boot_uuid': '335afc57-a0fb-49f6-8231-4cc0b6c89894',
                'generation_uuid': 'bb740b51-6fd7-4897-a623-1eb6c79717d7'}
    count = 0
    for state in range(4):
        word = encode(identity, state)
        assert decode(word, identity)['state'] == state
        a, b = int.from_bytes(word[4:], 'big'), int.from_bytes(word[:4], 'big')
        assert bytes(value for _, value in native_write_plan(a, b, 0)) == word
        assert native_write_plan(a, b, 31) == [(0xb7, 31)]
        count += 3
        for bit in range(64):
            damaged = bytearray(word); damaged[bit // 8] ^= 1 << (bit % 8)
            try: decode(bytes(damaged), identity)
            except ValueError: count += 1
            else: raise AssertionError('accepted single-bit mutation')
    for key in identity:
        other = dict(identity); other[key] = '00000000-0000-4000-8000-000000000001'
        try: decode(encode(identity, 3), other)
        except ValueError: count += 1
        else: raise AssertionError('accepted different external identity')
    words = [encode(identity, state) for state in range(4)] + [encode(identity, 0, 63), bytes(8)]
    accepted = rejected = 0
    # All byte-level mixtures of the selected old/new examples, not a universal CRC guarantee.
    for before, after in itertools.product(words, repeat=2):
        for mask in range(256):
            mixture = bytes(after[i] if mask & (1 << i) else before[i] for i in range(8))
            try: value = decode(mixture, identity)
            except ValueError: rejected += 1
            else:
                event = 1 if value['event'] == 'target_call_payload' else 63
                assert mixture == encode(identity, value['state'], event)
                assert mixture == before or mixture == after
                accepted += 1
            count += 1
    result = {'offline_checks_passed': count, 'mixed_byte_cases': accepted + rejected,
              'native_nonzero_phase_ignores_a_b_payload': True,
              'full_word_requires_phase_zero_branch': True,
              'phase_byte_preserved': 31, 'onchip_bytes': 8, 'identity_tag_bits': 32, 'crc_bits': 16,
              'production_ready': False, 'candidate_built': False,
              'limitations': ['Overwrites native B0..B6 detail; ownership/preservation unresolved.',
                             'May add up to seven native byte writes and change checksum path timing.',
                             'Cannot prove rtcRecordTracePoint returned or SLP_EN was issued.',
                             'CRC and a 32-bit tag are not authentication or an atomic commit.',
                             'Selected corruption simulations do not establish failure-reset retention.'],
              'hardware_interfaces': [], 'physical_writes': [], 'power_actions': []}
    (Path(__file__).resolve().parent / 'rtc-word-model-checks.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    check()
