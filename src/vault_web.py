from pathlib import Path
import re
from urllib.parse import urlencode

from PySide6.QtCore import QLockFile, QStandardPaths, QUrl
from PySide6.QtWidgets import QFileDialog
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest, QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView


def browser_input_url(text):
    text = text.strip()
    if not text:
        return QUrl()
    if re.match(r'^(?:[a-z]:[\\/]|file:|data:|javascript:|blob:|about:|\\\\)', text, re.IGNORECASE):
        raise ValueError('Digite um endereço HTTPS ou um termo de busca.')

    if re.match(r'^[a-z][a-z0-9+.-]*://', text, re.IGNORECASE):
        url = QUrl(text, QUrl.ParsingMode.StrictMode)
        if url.scheme() != 'https' or not url.isValid() or not url.host() or url.userInfo():
            raise ValueError('Digite um endereço HTTPS válido.')
        return url

    if not any(character.isspace() for character in text):
        url = QUrl('https://' + text, QUrl.ParsingMode.StrictMode)
        if url.isValid() and '.' in url.host() and not url.userInfo():
            return url
    return QUrl('https://www.google.com/search?' + urlencode({'q': text}))


class CloudPage(QWebEnginePage):
    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        return url.scheme() in ('https', 'blob') or url.toString() == 'about:blank'


class CloudView(QWebEngineView):
    def __init__(self, profile, parent=None):
        super().__init__(parent)
        self.setPage(CloudPage(profile, self))
        settings = self.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.NavigateOnDropEnabled, False)
        settings.setUnknownUrlSchemePolicy(QWebEngineSettings.UnknownUrlSchemePolicy.DisallowUnknownUrlSchemes)


def browser_profile(root, parent):
    root.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(root / 'profile.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        return QWebEngineProfile(parent)
    profile = QWebEngineProfile('Cloud', parent)
    profile.storage_lock = lock
    profile.setPersistentStoragePath(str(root / 'profile'))
    profile.setCachePath(str(root / 'cache'))
    return profile


def save_web_download(download, window, status):
    downloads = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
    name = Path(download.suggestedFileName()).name or 'download'
    initial = str(Path(downloads or Path.home()) / name)
    filename, _ = QFileDialog.getSaveFileName(window, 'Salvar arquivo da nuvem', initial)
    if not filename:
        return
    target = Path(filename)
    download.setDownloadDirectory(str(target.parent))
    download.setDownloadFileName(target.name)

    def state_changed(state):
        states = QWebEngineDownloadRequest.DownloadState
        if state == states.DownloadCompleted:
            status.setText(f'Arquivo baixado · {target.name}')
        elif state == states.DownloadInterrupted:
            status.setText(f'Falha ao baixar {target.name} · {download.interruptReasonString()}')
        elif state == states.DownloadCancelled:
            status.setText(f'Download cancelado · {target.name}')

    download.stateChanged.connect(state_changed)
    status.setText(f'Baixando {target.name}…')
    download.accept()
