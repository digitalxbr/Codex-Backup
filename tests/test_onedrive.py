from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from vault_core import VaultError
from vault_onedrive import OneDriveAccount, copy_to_onedrive


class OneDriveCopyTests(unittest.TestCase):
    def setUp(self):
        workspace = self.enterContext(TemporaryDirectory())
        self.root = Path(workspace)
        self.backup = self.root / 'Backup inicial.cvault'
        self.backup.write_bytes(b'backup de teste')
        synced = self.root / 'OneDrive simulado'
        synced.mkdir()
        self.account = OneDriveAccount('original', 'Conta de teste', synced)
        self.accounts = self.enterContext(patch('vault_onedrive.onedrive_accounts', return_value=[self.account]))

    def test_copy_keeps_original_and_reuses_identical_destination(self):
        target = copy_to_onedrive(self.backup, 'original')
        self.assertEqual(target, self.account.folder / self.backup.name)
        self.assertEqual(target.read_bytes(), self.backup.read_bytes())
        self.assertEqual(copy_to_onedrive(self.backup, 'original'), target)
        self.assertEqual(copy_to_onedrive(target, 'original'), target)
        self.assertEqual(list(self.account.folder.iterdir()), [target])

    def test_different_backup_with_same_name_is_preserved(self):
        self.account.folder.mkdir()
        existing = self.account.folder / self.backup.name
        existing.write_bytes(b'dados diferentes')
        target = copy_to_onedrive(self.backup, 'original')
        self.assertEqual(target.name, 'Backup inicial (2).cvault')
        self.assertEqual(target.read_bytes(), self.backup.read_bytes())
        self.assertEqual(existing.read_bytes(), b'dados diferentes')

    def test_unavailable_account_never_sends_to_a_different_account(self):
        self.accounts.return_value = [OneDriveAccount('outra', 'Outra conta', self.account.root)]
        with self.assertRaisesRegex(VaultError, 'indisponível'):
            copy_to_onedrive(self.backup, 'original')
        self.assertFalse(self.account.folder.exists())
        self.assertTrue(self.backup.is_file())

    def test_account_change_during_copy_cleans_unpublished_file(self):
        self.accounts.side_effect = [[self.account], []]
        with self.assertRaisesRegex(VaultError, 'mudou durante a cópia'):
            copy_to_onedrive(self.backup, 'original')
        self.assertEqual(list(self.account.folder.iterdir()), [])
        self.assertTrue(self.backup.is_file())

    def test_write_failure_leaves_only_the_local_backup(self):
        def interrupted(source, destination, length):
            destination.write(b'partial')
            raise OSError('falha simulada na gravação')

        with patch('vault_onedrive.shutil.copyfileobj', side_effect=interrupted):
            with self.assertRaisesRegex(OSError, 'falha simulada'):
                copy_to_onedrive(self.backup, 'original')
        self.assertEqual(list(self.account.folder.iterdir()), [])
        self.assertEqual(self.backup.read_bytes(), b'backup de teste')
