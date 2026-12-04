"""Integration checks use disposable folders; no live Codex database is modified."""
from pathlib import Path
import json
import sqlite3
import tempfile
import zipfile
import unittest
import shutil

from vault_core import Catalog, VaultEngine, VaultError, sha
from vault_projects import collect_projects, project_plan, restore_projects, remap_working_directory


class ProjectBackupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='vault-project-tests-')
        cls.root = Path(cls.temp.name)
        cls.folder = cls.root / 'source' / 'Codex'
        (cls.folder / 'empty' / 'nested').mkdir(parents=True)
        (cls.folder / '.git').mkdir()
        (cls.folder / '.git' / 'HEAD').write_text('ref: refs/heads/main\n')
        (cls.folder / 'A.txt').write_text('Olá, projeto!\n', encoding='utf-8')
        (cls.folder / 'Z.bin').write_bytes(bytes(range(256)) * 100)
        cls.engine = VaultEngine(guard=lambda: None)
        cls.backup = cls.root / 'project-only.cvault'
        projects, files = collect_projects([cls.folder], cls.backup, cls.root / '.codex', lambda _: None)
        cls.manifest = {'format': 'codex-vault/1', 'scope_model': 'immutable-rollout-id', 'chats': [], 'media': [], 'projects': projects, 'files': []}
        with zipfile.ZipFile(cls.backup, 'w', zipfile.ZIP_DEFLATED) as archive:
            for member, path in files.items():
                archive.write(path, member)
                cls.manifest['files'].append({'path': member, 'sha256': sha(path), 'bytes': path.stat().st_size})
            archive.writestr('manifest.json', json.dumps(cls.manifest))

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_roundtrip_hidden_binary_unicode_empty_and_repeat(self):
        target = self.root / 'roundtrip'
        plan = project_plan(self.engine, self.backup, target)
        self.assertEqual(3, len(plan['files']))
        result = restore_projects(self.engine, self.backup, target)
        self.assertEqual(3, result['restored_files'])
        self.assertTrue((target / 'Codex' / 'empty' / 'nested').is_dir())
        for path in self.folder.rglob('*'):
            if path.is_file(): self.assertEqual(sha(path), sha(target / 'Codex' / path.relative_to(self.folder)))
        self.assertEqual(0, restore_projects(self.engine, self.backup, target)['restored_files'])
        self.assertEqual(str(target / 'Codex' / 'empty'), remap_working_directory(str(self.folder / 'empty'), result['mapping']))
        self.assertEqual(str(self.root / 'unrelated'), remap_working_directory(str(self.root / 'unrelated'), result['mapping']))

    def test_conflict_blocks_all_writes(self):
        target = self.root / 'conflict'
        (target / 'Codex').mkdir(parents=True)
        keep = target / 'Codex' / 'Z.bin'; keep.write_bytes(b'keep my edits')
        self.assertTrue(project_plan(self.engine, self.backup, target)['conflicts'])
        with self.assertRaises(VaultError): restore_projects(self.engine, self.backup, target)
        self.assertEqual(b'keep my edits', keep.read_bytes())
        self.assertFalse((target / 'Codex' / 'A.txt').exists())

    def test_mid_install_failure_rolls_back_new_files(self):
        import vault_projects
        target = self.root / 'rollback'
        real_copy = vault_projects.shutil.copyfileobj
        def injected(reader, writer, *args):
            if Path(writer.name).name == 'Z.bin': raise OSError('injected write failure')
            return real_copy(reader, writer, *args)
        vault_projects.shutil.copyfileobj = injected
        try:
            with self.assertRaisesRegex(OSError, 'injected write failure'):
                restore_projects(self.engine, self.backup, target)
        finally:
            vault_projects.shutil.copyfileobj = real_copy
        self.assertFalse(target.exists())

    def test_no_self_inclusion_overlapping_roots_or_windows_aliases(self):
        with self.assertRaises(VaultError): collect_projects([self.folder], self.folder / 'backup.cvault', self.root / '.codex', lambda _: None)
        with self.assertRaises(VaultError): collect_projects([self.folder, self.folder / 'empty'], self.root / 'x.cvault', self.root / '.codex', lambda _: None)
        bad = json.loads(json.dumps(self.manifest)); bad['projects'][0]['directories'].append('..')
        path = self.root / 'unsafe.cvault'
        with zipfile.ZipFile(self.backup) as source, zipfile.ZipFile(path, 'w') as archive:
            for name in source.namelist(): archive.writestr(name, json.dumps(bad) if name == 'manifest.json' else source.read(name))
        with self.assertRaises(VaultError): self.engine.verify_backup(path)


if __name__ == '__main__': unittest.main(verbosity=2)
