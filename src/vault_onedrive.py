from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import winreg

from vault_core import VaultError


@dataclass(frozen=True)
class OneDriveAccount:
    key: str
    name: str
    root: Path

    @property
    def folder(self):
        return self.root / 'Codex Backup'


def onedrive_accounts():
    try:
        accounts = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\OneDrive\Accounts')
    except OSError:
        return []
    result = []
    with accounts:
        for index in range(winreg.QueryInfoKey(accounts)[0]):
            try:
                slot = winreg.EnumKey(accounts, index)
                if slot != 'Personal' and not (slot.startswith('Business') and slot[8:].isdigit()):
                    continue
                with winreg.OpenKey(accounts, slot) as account:
                    email = winreg.QueryValueEx(account, 'UserEmail')[0].strip()
                    root = Path(winreg.QueryValueEx(account, 'UserFolder')[0])
                if email and root.is_absolute() and root.is_dir():
                    key = hashlib.sha256(f'{slot}:{email.casefold()}'.encode()).hexdigest()
                    name = 'Pessoal' if slot == 'Personal' else 'Trabalho ou escola'
                    result.append(OneDriveAccount(key, f'{email} · {name}', root))
            except (OSError, AttributeError, TypeError):
                continue
    return result


def onedrive_executable():
    for variable, relative in (
        ('LOCALAPPDATA', 'Microsoft/OneDrive/OneDrive.exe'),
        ('ProgramW6432', 'Microsoft OneDrive/OneDrive.exe'),
        ('ProgramFiles', 'Microsoft OneDrive/OneDrive.exe'),
        ('ProgramFiles(x86)', 'Microsoft OneDrive/OneDrive.exe'),
    ):
        base = os.environ.get(variable)
        if base:
            executable = Path(base) / relative
            if executable.is_file():
                return executable
    return None


def same_content(left, right):
    if left.stat().st_size != right.stat().st_size:
        return False
    with left.open('rb') as first, right.open('rb') as second:
        while chunk := first.read(1024 * 1024):
            if chunk != second.read(len(chunk)):
                return False
    return True


def copy_to_onedrive(source, account_key):
    account = next((a for a in onedrive_accounts() if a.key == account_key), None)
    if not account:
        raise VaultError('A conta escolhida do OneDrive está indisponível. Abra o OneDrive e confira a conexão.')
    source = Path(source)
    if source.suffix.casefold() != '.cvault' or not source.is_file():
        raise VaultError('O arquivo .cvault não está disponível neste computador.')
    folder = account.folder
    folder.mkdir(exist_ok=True)
    if folder.is_symlink() or folder.is_junction() or folder.resolve().parent != account.root.resolve():
        raise VaultError('A pasta Codex Backup no OneDrive aponta para outro local. Confira a pasta no Explorador.')
    source = source.resolve()
    if source.parent == folder.resolve():
        return source

    fd, name = tempfile.mkstemp(prefix='codex-backup-', suffix='.tmp', dir=folder)
    temporary = Path(name)
    try:
        with os.fdopen(fd, 'wb') as output, source.open('rb') as original:
            shutil.copyfileobj(original, output, 1024 * 1024)
        active = next((a for a in onedrive_accounts() if a.key == account_key), None)
        if active != account:
            raise VaultError('A conta do OneDrive mudou durante a cópia. Escolha a conta de destino novamente.')
        for number in range(1, 1000):
            name = source.name if number == 1 else f'{source.stem} ({number}){source.suffix}'
            target = folder / name
            try:
                # On Windows rename fails if another file already occupies the destination.
                temporary.rename(target)
                return target
            except FileExistsError:
                if target.is_file() and not target.is_symlink() and same_content(temporary, target):
                    return target
        raise VaultError('Há muitos arquivos com esse nome no OneDrive. Use outro nome para este backup.')
    finally:
        temporary.unlink(missing_ok=True)
