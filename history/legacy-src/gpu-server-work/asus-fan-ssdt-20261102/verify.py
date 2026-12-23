#!/usr/bin/env python3
"""Offline prerequisite checks. Never evaluates AML or writes physical EFI."""
import hashlib
import json
from pathlib import Path
import plistlib
import re

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent.parent


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    dsdt = (BASE / 'evidence/live-acpi/DSDT.aml').read_bytes()
    prior = (ROOT / 'work/asus-sleep-case/acpi-direct/DSDT.aml').read_bytes()
    asl = (ROOT / 'work/asus-sleep-case/acpi-direct/DSDT.dsl').read_text()
    upstream = (BASE / 'reference/SSDT-FAN-upstream.dsl').read_text()
    doc = (BASE / 'reference/FAN-CONTROL-upstream.md').read_bytes()
    config = plistlib.loads((BASE / 'reference/config-upstream.plist').read_bytes())
    qae_patch = [p for p in config['ACPI']['Patch'] if p['Find'] == b'_QAE']
    qlib_calls = re.findall(r'^\s+QLIB\s*\(([^)]*)\)', asl, re.M)
    # Binary count is relevant: this is exactly the upstream OC patch pattern.
    checks = {
        'fresh_dsdt_matches_prior': dsdt == prior,
        'dsdt_header_length_matches': int.from_bytes(dsdt[4:8], 'little') == len(dsdt),
        'dsdt_checksum_valid': sum(dsdt) % 256 == 0,
        'upstream_qae_patch_exists': len(qae_patch) == 1,
        'upstream_qae_patch_zero_hits_on_this_dsdt': dsdt.count(b'_QAE') == 0,
        'upstream_uses_pci0': '\\_SB.PCI0.LPCB.EC0' in upstream,
        'local_uses_pc00': 'Scope (_SB.PC00.LPCB.EC0)' in asl,
        'upstream_uses_110018': '0x00110018' in upstream,
        'local_has_110019_read_and_write': asl.count('If ((IIA0 == 0x00110019))') == 2,
        'local_wmnb_requires_dword_at_offset_16': 'CreateDWordField (Arg2, 0x10, IIA4)' in asl,
        'upstream_allocates_8_byte_buffer': 'Buffer (0x08)' in upstream,
        'local_has_original_profile_read': 'Method (GQFS, 0, NotSerialized)' in asl,
        'local_has_original_profile_set': 'Method (FANL, 1, Serialized)' in asl,
        'no_literal_qlib_fan_calls_in_dsdt': all(v.strip() not in ('0x24', '0x25') for v in qlib_calls),
        'upstream_documents_hotkey_failure': b'does **not** change the fan mode' in doc,
        'pinned_and_current_upstream_doc_match': doc == (BASE / 'reference/FAN-CONTROL-current.md').read_bytes(),
    }
    before = (BASE / 'evidence/config-before.plist').read_bytes()
    current = Path('/Volumes/OC/EFI/OC/config.plist')
    checks['physical_config_unchanged_since_snapshot'] = current.exists() and current.read_bytes() == before
    result = {
        'date_local': '2026-11-02',
        'kind': 'offline_incompatibility_and_prerequisite_audit_not_runtime_control_test',
        'upstream_file_commit': '44c52d4950dbfb2cb118f79eaa72b0681cf54d4a',
        'fresh_dsdt_sha256': digest(dsdt),
        'fresh_dsdt_length': len(dsdt),
        'qae_binary_hits': dsdt.count(b'_QAE'),
        'qlib_literal_arguments': qlib_calls,
        'config_snapshot_sha256': digest(before),
        'upstream_ssdt_sha256': digest(upstream.encode()),
        'upstream_fan_doc_sha256': digest(doc),
        'checks': checks,
        'all_audit_checks_match': all(checks.values()),
        'installable_candidate': False,
        'runtime_hotkey_route': 'not established',
        'user_observation': 'Fn + letter F has no visible or audible effect',
    }
    (BASE / 'evidence/verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if all(checks.values()) else 1


if __name__ == '__main__':
    raise SystemExit(main())
