import json
import os
from pathlib import Path
import tempfile
import unittest

from vault_core import app_data


class RenameTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='codex-backup-brand-')
        self.before = os.environ.get('LOCALAPPDATA')
        os.environ['LOCALAPPDATA'] = self.temp.name

    def tearDown(self):
        if self.before is None: os.environ.pop('LOCALAPPDATA', None)
        else: os.environ['LOCALAPPDATA'] = self.before
        self.temp.cleanup()

    def test_settings_and_recovery_are_preserved_after_rename(self):
        old = Path(self.temp.name) / 'CodexVault'; old.mkdir()
        (old / 'settings.json').write_text(json.dumps({'backup_dir': 'E:\\', 'history': ['completed backup']}))
        recovery = old / 'restores' / 'example'; recovery.mkdir(parents=True)
        (recovery / 'state-before.sqlite').write_bytes(b'preserve recovery bytes')
        current = app_data()
        self.assertEqual('CodexBackup', current.name)
        self.assertFalse(old.exists())
        self.assertEqual({'backup_dir': 'E:\\', 'history': ['completed backup']}, json.loads((current / 'settings.json').read_text()))
        self.assertEqual(b'preserve recovery bytes', (current / 'restores' / 'example' / 'state-before.sqlite').read_bytes())
        self.assertEqual(current, app_data())

    def test_existing_new_settings_are_never_overwritten(self):
        base = Path(self.temp.name)
        for name, data in [('CodexVault', 'legacy'), ('CodexBackup', 'new')]:
            folder = base / name; folder.mkdir(); (folder / 'settings.json').write_text(data)
        self.assertEqual('new', (app_data() / 'settings.json').read_text())
        self.assertEqual('legacy', (base / 'CodexVault' / 'settings.json').read_text())


if __name__ == '__main__': unittest.main(verbosity=2)
