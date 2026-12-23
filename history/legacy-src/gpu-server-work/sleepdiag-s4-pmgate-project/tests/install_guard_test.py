"""Exercise installer transactions in temporary fixture directories only."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

SOURCE = Path(__file__).resolve().parents[1] / 'package/manage_candidate.py'

class InstallGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        spec = importlib.util.spec_from_file_location('candidate_manager', SOURCE)
        self.m = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.m)
        m = self.m; root = Path(self.tmp.name)
        m.HERE = root / 'package'; m.HERE.mkdir()
        m.OC = root / 'EFI/OC'; m.OC.mkdir(parents=True)
        m.ACTIVE = m.OC / 'Kexts/NootedGreen.kext'; m.ACTIVE.mkdir(parents=True)
        m.CONFIG = m.OC / 'config.plist'; m.CONFIG.write_bytes(b'unchanged config')
        (m.ACTIVE / 'binary').write_bytes(b'S2')
        for name, data in [('candidate-S4', b'S4'), ('rollback-S2', b'S2')]:
            p = m.HERE / name / 'NootedGreen.kext'; p.mkdir(parents=True)
            (p / 'binary').write_bytes(data)
        m.IDENTITY = {'config_sha256': m.digest(m.CONFIG),
                      'candidate': m.bundle(m.HERE/'candidate-S4/NootedGreen.kext'),
                      'rollback': m.bundle(m.HERE/'rollback-S2/NootedGreen.kext')}
        self.runner = mock.patch.object(m.subprocess, 'run')
        self.runner.start()

    def tearDown(self):
        self.runner.stop(); self.tmp.cleanup()

    def test_install_and_rollback_preserve_config(self):
        m = self.m
        with mock.patch('builtins.print'):
            m.apply('install'); self.assertEqual(m.check(), 'S4')
            m.apply('rollback'); self.assertEqual(m.check(), 'S2')
        self.assertEqual(m.CONFIG.read_bytes(), b'unchanged config')
        self.assertFalse(json.loads((m.HERE/'installation.json').read_text())['reboot_requested'])

    def test_drift_rejected(self):
        m = self.m; m.CONFIG.write_bytes(b'changed')
        with self.assertRaises(RuntimeError): m.apply('install')
        self.assertEqual((m.ACTIVE/'binary').read_bytes(), b'S2')

    def test_commit_failure_restores_previous_active(self):
        m = self.m; rename = m.os.rename
        def fail_stage(src, dst):
            if Path(src).name.startswith('.NootedGreen-stage-'):
                raise OSError('simulated commit failure')
            return rename(src, dst)
        with mock.patch.object(m.os, 'rename', side_effect=fail_stage):
            with self.assertRaises(OSError): m.apply('install')
        self.assertEqual(m.check(), 'S2')

    def test_withdrawn_install_rejected(self):
        m = self.m
        (m.HERE/'WITHDRAWN.json').write_text('{}')
        with self.assertRaises(RuntimeError): m.apply('install')
        self.assertEqual(m.check(), 'S2')

if __name__ == '__main__': unittest.main()
