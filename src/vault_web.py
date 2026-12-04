from pathlib import Path

from PySide6.QtCore import QLockFile, QStandardPaths, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFileDialog, QLabel
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest, QWebEngineLoadingInfo, QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView


class CloudPage(QWebEnginePage):
    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        return url.scheme() in ('https', 'blob') or url.toString() == 'about:blank'


class CloudView(QWebEngineView):
    navigation_changed = Signal()

    def __init__(self, profile, service_url, parent=None):
        super().__init__(parent)
        self.service_url = QUrl(service_url)
        self.state = 'idle'
        self.progress = 0
        self.requested_stop = False
        self.display_url = QUrl(self.service_url)
        page = CloudPage(profile, self)
        page.setBackgroundColor(QColor('#f8fbff'))
        self.setPage(page)
        self.surface_cover = QLabel('Carregando página…', self)
        self.surface_cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.surface_cover.setObjectName('CloudSurfaceCover')
        settings = self.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.NavigateOnDropEnabled, False)
        settings.setUnknownUrlSchemePolicy(QWebEngineSettings.UnknownUrlSchemePolicy.DisallowUnknownUrlSchemes)
        self.slow_timer = QTimer(self)
        self.slow_timer.setSingleShot(True)
        self.slow_timer.setInterval(20000)
        self.slow_timer.timeout.connect(self.mark_slow)
        self.page().loadingChanged.connect(self.on_loading_changed)
        self.loadProgress.connect(self.on_progress)
        self.urlChanged.connect(self.on_url_changed)
        self.renderProcessTerminated.connect(self.on_renderer_terminated)

    def start_service(self):
        if self.state == 'idle':
            self.load(self.service_url)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.surface_cover.setGeometry(self.rect())

    def showEvent(self, event):
        super().showEvent(event)
        self.surface_cover.raise_()

    def on_url_changed(self, url):
        if url.scheme() == 'https' and url.host():
            self.display_url = QUrl(url)
        self.navigation_changed.emit()

    def on_loading_changed(self, info):
        status = QWebEngineLoadingInfo.LoadStatus
        event = info.status()
        if event == status.LoadStartedStatus:
            self.surface_cover.setText('Carregando página…')
            self.surface_cover.raise_()
            self.state = 'loading'
            self.progress = 0
            self.requested_stop = False
            self.slow_timer.start()
        else:
            self.slow_timer.stop()
            if self.state == 'crashed' or (self.state == 'failed' and event == status.LoadStoppedStatus):
                return
            if event == status.LoadFailedStatus and not self.requested_stop:
                failed_url = info.url()
                if failed_url.scheme() == 'https' and failed_url.host():
                    self.display_url = QUrl(failed_url)
                self.state = 'failed'
            elif self.requested_stop and not info.isDownload():
                self.state = 'stopped'
            else:
                self.state = 'ready'
            self.requested_stop = False
            self.surface_cover.hide()
        self.navigation_changed.emit()

    def on_progress(self, value):
        self.progress = value
        self.navigation_changed.emit()

    def mark_slow(self):
        if self.state == 'loading':
            self.state = 'slow'
            self.navigation_changed.emit()

    def on_renderer_terminated(self, *_):
        self.slow_timer.stop()
        self.state = 'crashed'
        self.surface_cover.setText('Página indisponível')
        self.surface_cover.show()
        self.surface_cover.raise_()
        self.navigation_changed.emit()

    def stop_loading(self):
        self.requested_stop = True
        self.stop()

    def refresh_page(self):
        if self.state in ('failed', 'crashed', 'stopped'):
            self.load(self.display_url)
        else:
            self.reload()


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


def save_web_download(download, window, report_status):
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
            report_status(f'Arquivo baixado · {target.name}', False)
        elif state == states.DownloadInterrupted:
            report_status(f'Falha ao baixar {target.name} · {download.interruptReasonString()}', False)
        elif state == states.DownloadCancelled:
            report_status(f'Download cancelado · {target.name}', False)

    download.stateChanged.connect(state_changed)
    report_status(f'Baixando {target.name}…', True)
    download.accept()
