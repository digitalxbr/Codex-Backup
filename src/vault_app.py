from __future__ import annotations

import base64
import hashlib
import html
import json
import os
from pathlib import Path
import sys
from datetime import datetime
import traceback
import zipfile

import markdown2
from PySide6.QtCore import Qt, QSize, QUrl, QObject, Signal, QRunnable, QThreadPool, QTimer, QStorageInfo, QStandardPaths
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPixmap, QPainter, QImageReader, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton, QToolButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QStackedWidget, QLineEdit, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QCheckBox, QFileDialog,
    QMessageBox, QDialog, QTextBrowser, QProgressBar, QComboBox, QScrollArea,
    QMenu, QSizePolicy, QStyle, QStyleOptionButton, QSplitter, QListWidget, QTabBar,
)

from vault_core import Catalog, VaultEngine, VaultError, app_data, default_home, human_size, normalized_path, now, APP_VERSION
from vault_web import CloudView, browser_input_url, browser_profile, save_web_download


CLOUD_TABS = (
    ('Página inicial', 'home', None),
    ('Google Drive', 'folder', 'https://drive.google.com/drive/my-drive'),
    ('GitHub', 'layers', 'https://github.com/'),
    ('pCloud', 'cloud-upload', 'https://my.pcloud.com/'),
    ('Internxt', 'lock', 'https://drive.internxt.com/'),
    ('Proton Drive', 'shield', 'https://drive.proton.me/'),
    ('iCloud Drive', 'cloud', 'https://www.icloud.com/iclouddrive/'),
    ('MEGA', 'mega', 'https://mega.nz/'),
    ('Icedrive', 'snowflake', 'https://icedrive.net/dashboard'),
)

CLOUD_SERVICES = (
    ('Armazenar em uma conta', 'cloud', (
        ('Dropbox', 'https://www.dropbox.com/home'),
        ('Box', 'https://app.box.com/'),
        ('Koofr', 'https://app.koofr.net/'),
        ('Filen', 'https://drive.filen.io/'),
        ('kDrive', 'https://ksuite.infomaniak.com/kdrive'),
        ('MediaFire', 'https://www.mediafire.com/myfiles/'),
    )),
    ('Transferir por link', 'export', (
        ('Gofile', 'https://gofile.io/'),
        ('SwissTransfer', 'https://www.swisstransfer.com/'),
        ('WeTransfer', 'https://wetransfer.com/'),
        ('Filemail', 'https://www.filemail.com/'),
    )),
)


def documents_folder():
    path = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    return Path(path) if path else Path.home() / 'Documents'

ICONS = {
    'home': '<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z"/>',
    'chat': '<path d="M21 12a8 8 0 0 1-8 8H8l-5 3 1-6a8 8 0 0 1-1-5 8 8 0 0 1 8-8h2a8 8 0 0 1 8 8z"/>',
    'layers': '<path d="m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5"/>',
    'cloud': '<path d="M6 18a5 5 0 1 1 .7-9.9A6 6 0 0 1 18 7a5.5 5.5 0 0 1 .5 11z"/>',
    'cloud-upload': '<path d="M8 19H6a5 5 0 1 1 .7-9.9A6 6 0 0 1 18 8a5.5 5.5 0 0 1 .5 11H16M12 21v-9m-3 3 3-3 3 3"/>',
    'lock': '<rect x="5" y="10" width="14" height="11" rx="3"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 5v2"/>',
    'mega': '<circle cx="12" cy="12" r="9"/><path d="M7.5 15.5v-7l4.5 4 4.5-4v7"/>',
    'snowflake': '<path d="M12 2v20M3.3 7l17.4 10M3.3 17 20.7 7M9 4l3 3 3-3m-6 16 3-3 3 3M4 10l4-1-1-4m13 9-4 1 1 4M4 14l4 1-1 4m13-9-4-1 1-4"/>',
    'restore': '<path d="M3 11a9 9 0 1 1 2.3 7M3 4v7h7M12 7v6l4 2"/>',
    'history': '<circle cx="12" cy="12" r="9"/><path d="M12 6v7l4 2"/>',
    'settings': '<path d="m9 3-1 3-3 1-2 4 2 2v4l4 2 3-1 3 1 4-2v-4l2-2-2-4-3-1-1-3z"/><circle cx="12" cy="12" r="3"/>',
    'database': '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>',
    'eye': '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    'download': '<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/>',
    'more': '<circle cx="12" cy="4" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="12" cy="20" r="1"/>',
    'search': '<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',
    'list': '<path d="M8 6h13M8 12h13M8 18h13M3 6h1M3 12h1M3 18h1"/>',
    'grid': '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    'check': '<path d="m5 12 4 4L20 5"/>',
    'shield': '<path d="m12 2 9 4v6c0 6-9 10-9 10S3 18 3 12V6z"/><path d="m8 12 3 3 5-6"/>',
    'folder': '<path d="M3 6h7l2 3h9v11H3z"/>',
    'refresh': '<path d="M20 7a9 9 0 0 0-15-2L2 8m0-6v6h6M4 17a9 9 0 0 0 15 2l3-3m0 6v-6h-6"/>',
    'arrow': '<path d="m9 5 7 7-7 7"/>',
    'left': '<path d="m15 5-7 7 7 7"/>',
    'plus': '<path d="M12 4v16M4 12h16"/>',
    'image': '<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8" cy="8" r="2"/><path d="m3 17 6-6 4 4 3-3 5 5"/>',
    'export': '<path d="M13 3h8v8m0-8L10 14M9 4H3v17h17v-6"/>',
    'vault': '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/><path d="M12 7v3m0 4v3M7 12h3m4 0h3"/>',
}


def icon(name, color='#252525', size=24):
    body = ICONS.get(name, ICONS['chat'])
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
           'fill="none" stroke="%s" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">%s</svg>') % (color, body)
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


def label(text, name='', size=None, bold=False):
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    if size:
        font = widget.font(); font.setPointSize(size); font.setBold(bold); widget.setFont(font)
    return widget


def button(text, symbol=None, primary=False, callback=None):
    widget = QPushButton(text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if symbol:
        widget.setIcon(icon(symbol, '#ffffff' if primary else '#333333', 19))
        widget.setIconSize(QSize(19, 19))
    widget.setProperty('primary', primary)
    if callback:
        widget.clicked.connect(callback)
    return widget


def tool(symbol, tooltip, callback=None):
    widget = QToolButton()
    widget.setIcon(icon(symbol, size=19)); widget.setIconSize(QSize(19, 19))
    widget.setToolTip(tooltip); widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.setFixedSize(32, 32)
    if callback:
        widget.clicked.connect(callback)
    return widget


def date_text(value):
    try:
        date = datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone() if isinstance(value, str) else datetime.fromtimestamp(value)
        return date.strftime('%d/%m/%Y, %H:%M')
    except (ValueError, TypeError, OSError):
        return '—'


STYLE = '''
QWidget {font-family: "Segoe UI";font-size: 13px;color:#242424;}
QMainWindow, QDialog {background:#ffffff;}
QFrame#Sidebar {background:#f7f7f6;border-right:1px solid #e6e6e4;}
QLabel#Brand {font-size:23px;font-weight:700;letter-spacing:-0.8px;}
QLabel#Muted {color:#858585;font-size:12px;}
QLabel#PageTitle {font-size:26px;font-weight:650;letter-spacing:-0.5px;}
QLabel#WelcomeTitle {font-size:28px;font-weight:700;letter-spacing:-0.6px;}
QLabel#Subtitle {font-size:14px;color:#686868;}
QLabel#StatValue {font-size:24px;font-weight:650;}
QFrame#Card {background:white;border:1px solid #e6e6e4;border-radius:13px;}
QFrame#Welcome {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #fcfcfb,stop:1 #f3f3f1);border:1px solid #e9e9e6;border-radius:15px;}
QPushButton {background:#ffffff;border:1px solid #dededb;border-radius:9px;padding:10px 16px;font-weight:550;min-height:19px;}
QPushButton:hover {background:#f4f4f2;border-color:#c8c8c5;}
QPushButton:disabled {color:#a5a5a5;background:#f5f5f4;border-color:#e8e8e6;}
QPushButton[primary="true"] {background:#191919;color:#ffffff;border-color:#191919;}
QPushButton[primary="true"]:hover {background:#353535;}
QPushButton[primary="true"]:disabled {background:#ededeb;color:#898989;border-color:#ededeb;}
QPushButton[primary="true"]:disabled:hover {background:#ededeb;}
QPushButton#RestoreOptions {padding-right:28px;}
QPushButton#RestoreOptions::menu-indicator {subcontrol-position:right center;right:11px;}
QPushButton#Nav {text-align:left;border:0;background:transparent;padding:12px 15px;border-radius:9px;font-size:14px;font-weight:500;}
QPushButton#Nav:checked {background:#eaeae8;font-weight:650;}
QPushButton#Nav:hover {background:#efefec;}
QToolButton {background:transparent;border:none;border-radius:7px;padding:5px;}
QToolButton:hover {background:#eaeae7;}
QToolButton:checked {background:#202020;}
QLineEdit {background:#ffffff;border:1px solid #dededb;border-radius:9px;padding:10px 12px;selection-background-color:#dedede;}
QLineEdit:focus {border-color:#999995;}
QComboBox {border:1px solid #dededb;border-radius:8px;background:white;padding:8px 12px;min-width:105px;}
QComboBox::drop-down {border:0;width:20px;}
QTableWidget {background:white;border:1px solid #e6e6e3;border-radius:12px;gridline-color:#eeeeeb;selection-background-color:#f3f3f0;outline:0;}
QTableWidget::item {border-bottom:1px solid #efefec;padding:8px 12px;}
QTableWidget::item:selected {color:#222;background:#f4f4f1;}
QHeaderView::section {background:#f8f8f6;border:none;border-bottom:1px solid #e7e7e4;padding:13px 12px;text-align:left;color:#676767;font-size:12px;font-weight:500;}
QCheckBox::indicator {width:16px;height:16px;border:1px solid #cfcfcb;border-radius:4px;background:white;}
QCheckBox::indicator:checked {background:#1e1e1e;border-color:#1e1e1e;}
QProgressBar {background:#e8e8e4;border:0;border-radius:3px;max-height:6px;min-height:6px;}
QProgressBar::chunk {background:#292929;border-radius:3px;}
QScrollBar:vertical {width:8px;background:transparent;}
QScrollBar::handle:vertical {background:#d5d5d0;border-radius:4px;min-height:35px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QTextBrowser {border:0;background:white;padding:10px;}
QMenu {background:white;border:1px solid #ddd;border-radius:8px;padding:6px;}
QMenu::item {padding:9px 24px 9px 13px;}
QMenu::item:selected {background:#efefed;border-radius:5px;}
QFrame#Segmented {background:#fafaf8;border:1px solid #e2e2de;border-radius:10px;}
QPushButton#Segment {border:0;background:transparent;padding:8px 17px;border-radius:8px;font-weight:500;}
QPushButton#Segment:checked {background:#202020;color:white;}
QLabel#Pill {background:#efefeb;border-radius:6px;padding:4px 8px;color:#686864;font-size:11px;}
QFrame#Drop {border:1px dashed #c9c9c3;border-radius:14px;background:#fbfbf9;}
QLabel#Good {color:#21845b;font-size:12px;}
QLabel#Bad {color:#ad692c;font-size:12px;}
QToolTip {background:white;color:#333;border:1px solid #ddd;padding:6px;}
QFrame#CloudBrowser {background:#f5f8f7;border:1px solid #dbe5e1;border-radius:16px;}
QFrame#CloudTabStrip {background:#e7eeeb;border-top-left-radius:15px;border-top-right-radius:15px;}
QTabBar#CloudTabs::tab {background:transparent;color:#536861;border:1px solid transparent;border-bottom:0;
  border-top-left-radius:9px;border-top-right-radius:9px;padding:8px 6px;font-size:12px;font-weight:600;}
QTabBar#CloudTabs::tab:hover {background:#f0f5f3;}
QTabBar#CloudTabs::tab:selected {background:#ffffff;color:#173c34;border-color:#dce6e2;}
QToolButton#CloudServices {background:#f7faf8;color:#21483e;border:1px solid #cbded5;border-radius:8px;padding:5px 21px 5px 9px;font-weight:600;}
QToolButton#CloudServices:hover, QToolButton#CloudServices:pressed {background:#dcece4;border-color:#a9caba;}
QToolButton#CloudServices::menu-indicator {subcontrol-position:right center;right:7px;}
QFrame#CloudToolbar {background:white;border-bottom:1px solid #dfe8e4;}
QLineEdit#CloudLocation {background:#f0f5f3;color:#29473e;border:1px solid #dce8e2;border-radius:15px;padding:7px 12px;}
QLineEdit#CloudLocation:focus {background:#ffffff;border-color:#438674;}
QLabel#CloudQuiet {color:#546b63;font-size:12px;}
QFrame#CloudStart {background:qradialgradient(cx:0.5,cy:0.34,radius:0.75,stop:0 #e3f1e9,stop:0.75 #f7faf8,stop:1 #f9fbfa);}
QLabel#CloudStartIcon {background:#d8ebe1;border:1px solid #cce3d8;border-radius:18px;}
QLabel#CloudStartTitle {color:#153830;font-size:36px;font-weight:700;}
QLineEdit#CloudSearch {background:#ffffff;color:#183a31;border:1px solid #bdcfc6;border-radius:12px;padding:12px;font-size:15px;}
QLineEdit#CloudSearch:focus {border-color:#438674;}
QPushButton#CloudSearchSubmit {background:#216451;color:#ffffff;border-color:#216451;min-height:23px;}
QPushButton#CloudSearchSubmit:hover {background:#194e40;border-color:#194e40;}
QPushButton#CloudSearchSubmit:focus {border:2px solid #102f27;}
'''


class Signals(QObject):
    done = Signal(object)
    error = Signal(str)
    progress = Signal(str)


class Task(QRunnable):
    def __init__(self, function):
        super().__init__(); self.function = function; self.signals = Signals()

    def run(self):
        try:
            result = self.function(self.signals.progress.emit)
            self.signals.done.emit(result)
        except Exception as exc:
            try:
                with (app_data() / 'errors.log').open('a', encoding='utf-8') as stream:
                    stream.write(now() + '\n' + traceback.format_exc() + '\n')
            except OSError:
                pass
            self.signals.error.emit(str(exc))


class CheckHeader(QHeaderView):
    toggled = Signal(bool)

    def __init__(self, parent):
        super().__init__(Qt.Orientation.Horizontal, parent); self.checked = False

    def paintSection(self, painter, rect, index):
        super().paintSection(painter, rect, index)
        if index == 0:
            option = QStyleOptionButton()
            option.rect = self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option)
            option.rect.moveCenter(rect.center())
            option.state = QStyle.StateFlag.State_Enabled | (QStyle.StateFlag.State_On if self.checked else QStyle.StateFlag.State_Off)
            self.style().drawControl(QStyle.ControlElement.CE_CheckBox, option, painter)

    def mousePressEvent(self, event):
        if self.logicalIndexAt(event.position().toPoint()) == 0:
            self.checked = not self.checked; self.viewport().update(); self.toggled.emit(self.checked)
        else:
            super().mousePressEvent(event)


class SafeBrowser(QTextBrowser):
    def loadResource(self, resource_type, name):
        if name.scheme() in ('http', 'https'):
            return None
        return super().loadResource(resource_type, name)


class Preview(QDialog):
    def __init__(self, catalog, chat, parent=None):
        super().__init__(parent)
        self.catalog = catalog; self.chat = chat; self.messages = catalog.messages(chat)
        self.page_size = 60; self.end = len(self.messages)
        self.setWindowTitle(chat.title + ' — Codex Backup')
        self.resize(1050, 850); self.setMinimumSize(720, 500)
        layout = QVBoxLayout(self); layout.setContentsMargins(24, 20, 24, 16); layout.setSpacing(12)
        top = QHBoxLayout(); title = label(chat.title, size=18, bold=True); top.addWidget(title, 1)
        top.addWidget(button('Exportar HTML', 'export', callback=self.export))
        layout.addLayout(top)
        self.meta = label('', 'Muted'); layout.addWidget(self.meta)
        self.browser = SafeBrowser(); self.browser.setOpenLinks(False)
        self.browser.anchorClicked.connect(self.open_link); layout.addWidget(self.browser, 1)
        nav = QHBoxLayout(); self.older = button('Mensagens anteriores', 'left', callback=self.previous)
        self.newer = button('Mais recentes', 'arrow', callback=self.next)
        nav.addWidget(self.older); nav.addStretch(); self.counter = label('', 'Muted'); nav.addWidget(self.counter); nav.addStretch(); nav.addWidget(self.newer)
        layout.addLayout(nav)
        self.render()

    def image_path(self, value):
        if value.startswith('data:image/') and ';base64,' in value:
            data = base64.b64decode(value.split(',', 1)[1])
            ext = '.png' if data.startswith(b'\x89PNG') else '.jpg'
            path = app_data() / 'viewer-images' / (hashlib.sha256(data).hexdigest() + ext)
            path.parent.mkdir(exist_ok=True)
            if not path.exists():
                path.write_bytes(data)
            return path
        from vault_core import local_path
        if hasattr(self.catalog, '_preview_media'):
            cached = self.catalog._preview_media.get(normalized_path(value))
            if cached and cached.is_file():
                return cached
        path = local_path(value)
        return path if path.is_file() else None

    def document(self, messages, standalone=False):
        parts = ['<html><head><meta charset="utf-8"><style>body{font-family:Segoe UI,Arial;font-size:14px;color:#262626;line-height:1.65;margin:16px 34px}p{margin:7px 0}pre{background:#f2f2ef;padding:16px;white-space:pre-wrap}code{font-family:Consolas;font-size:12px}h4{margin-bottom:6px}hr{border:0;border-top:1px solid #eeeeea;margin:22px 0}.when{font-size:11px;color:#92928b}blockquote{color:#777;border-left:3px solid #ddd;padding-left:12px}a{color:#316c57}img{border-radius:9px}</style></head><body>']
        for message in messages:
            who = 'Você' if message.role == 'user' else 'Codex' if message.role == 'assistant' else 'Imagem gerada'
            parts.append('<h4>' + who + ' <span class="when"> · ' + html.escape(date_text(message.timestamp)) + '</span></h4>')
            text = message.text
            if hasattr(self.catalog, '_preview_media'):
                from vault_core import rewrite_media
                text = rewrite_media(text, self.catalog._preview_media, 'text')
            parts.append(str(markdown2.markdown(text, safe_mode='escape', extras=['fenced-code-blocks', 'tables', 'break-on-newline'])))
            for value in message.images:
                path = self.image_path(value)
                if not path:
                    parts.append('<p class="when">Imagem referenciada não disponível nesta cópia.</p>')
                    continue
                size = QImageReader(str(path)).size()
                width = min(680, size.width()) if size.isValid() else 500
                height = int(width * size.height() / size.width()) if size.isValid() and size.width() else 350
                if height > 650:
                    width = int(width * 650 / height); height = 650
                if standalone:
                    mime = 'image/jpeg' if path.suffix.lower() in ('.jpg', '.jpeg') else 'image/png'
                    source = 'data:' + mime + ';base64,' + base64.b64encode(path.read_bytes()).decode()
                else:
                    source = QUrl.fromLocalFile(str(path)).toString()
                parts.append('<p><img src="' + html.escape(source, quote=True) + '" width="%d" height="%d"></p>' % (width, height))
            parts.append('<hr>')
        parts.append('</body></html>')
        return ''.join(parts)

    def render(self):
        start = max(0, self.end - self.page_size)
        self.browser.setHtml(self.document(self.messages[start:self.end]))
        self.meta.setText('%s mensagens e imagens · até %s · leitura direta dos arquivos' % (len(self.messages), date_text(self.messages[-1].timestamp) if self.messages else '—'))
        self.counter.setText('%s–%s de %s' % (start + 1 if self.messages else 0, self.end, len(self.messages)))
        self.older.setEnabled(start > 0); self.newer.setEnabled(self.end < len(self.messages))
        self.browser.verticalScrollBar().setValue(self.browser.verticalScrollBar().maximum())

    def previous(self):
        self.end = max(self.page_size, self.end - self.page_size); self.render()

    def next(self):
        self.end = min(len(self.messages), self.end + self.page_size); self.render()

    def export(self):
        filename = ''.join(c for c in self.chat.title if c.isalnum() or c in ' -_')[:70]
        path, _ = QFileDialog.getSaveFileName(self, 'Exportar conversa com imagens', filename + '.html', 'Página HTML (*.html)')
        if path:
            Path(path).write_text(self.document(self.messages, standalone=True), encoding='utf-8')
            QMessageBox.information(self, 'Exportação concluída', 'A conversa foi salva em HTML, com as imagens disponíveis embutidas.')

    def open_link(self, url):
        if url.scheme() in ('http', 'https', 'file'):
            QDesktopServices.openUrl(url)


class BackupOptions(QDialog):
    def __init__(self, folders, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Conteúdo do backup'); self.resize(690, 390)
        box = QVBoxLayout(self); box.setContentsMargins(24, 24, 24, 24); box.setSpacing(14)
        box.addWidget(label('Conversas e imagens serão incluídas', size=15, bold=True))
        self.include = QCheckBox('Incluir também as pastas dos projetos'); box.addWidget(self.include)
        note = label('As pastas selecionadas serão copiadas por completo, incluindo arquivos ocultos. Salve o .cvault fora dessas pastas.', 'Subtitle'); note.setWordWrap(True); box.addWidget(note)
        self.folders = QListWidget(); self.folders.addItems(folders); box.addWidget(self.folders, 1)
        row = QHBoxLayout(); row.addWidget(button('Adicionar pasta', 'plus', callback=self.add_folder)); row.addWidget(button('Remover da lista', callback=self.remove_folder)); row.addStretch(); box.addLayout(row)
        row = QHBoxLayout(); row.addStretch(); row.addWidget(button('Cancelar', callback=self.reject)); row.addWidget(button('Continuar', 'arrow', True, self.accept)); box.addLayout(row)

    def add_folder(self):
        path = QFileDialog.getExistingDirectory(self, 'Escolher pasta de projeto')
        if path and path not in self.paths(): self.folders.addItem(path)
        if path: self.include.setChecked(True)

    def remove_folder(self):
        self.folders.takeItem(self.folders.currentRow())

    def paths(self):
        return [self.folders.item(i).text() for i in range(self.folders.count())]


class VaultWindow(QMainWindow):
    def __init__(self, source=None):
        super().__init__()
        self.setWindowTitle('Codex Backup'); self.setWindowIcon(icon('vault', size=64))
        self.resize(1370, 910); self.setMinimumSize(1060, 720)
        self.settings_file = app_data() / 'settings.json'
        try:
            self.settings = json.loads(self.settings_file.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            self.settings = {}
        self.source = Path(source or self.settings.get('source') or default_home())
        self.backup_dir = Path(self.settings.get('backup_dir') or documents_folder() / 'Codex Backup')
        self.engine = VaultEngine(); self.catalog = None; self.selected = set(); self.visible_chats = []
        self.pool = QThreadPool(); self.pool.setMaxThreadCount(2); self.tasks = []; self.busy = False
        self.history_entries = self.settings.get('history', [])
        self.backups = []; self.current_backup = None; self.restore_manifest = None
        self.project_locations = {}; self.project_plan = None
        self.build_ui()
        QShortcut(QKeySequence('Ctrl+F'), self, activated=self.search.setFocus)
        QShortcut(QKeySequence('F5'), self, activated=self.refresh)
        QShortcut(QKeySequence('Ctrl+B'), self, activated=self.backup_selected)
        QShortcut(QKeySequence('Ctrl+O'), self, activated=self.choose_restore)
        QTimer.singleShot(100, self.refresh)

    def save_settings(self):
        self.settings.update(source=str(self.source), backup_dir=str(self.backup_dir), history=self.history_entries[-100:])
        self.settings_file.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2), encoding='utf-8')

    def add_history(self, operation, detail, status='Concluído'):
        self.history_entries.append({'date': now(), 'operation': operation, 'detail': detail, 'status': status})
        self.save_settings(); self.fill_history()

    def build_ui(self):
        central = QWidget(); self.setCentralWidget(central)
        shell = QHBoxLayout(central); shell.setContentsMargins(0, 0, 0, 0); shell.setSpacing(0)
        sidebar = QFrame(); sidebar.setObjectName('Sidebar'); sidebar.setFixedWidth(228)
        side = QVBoxLayout(sidebar); side.setContentsMargins(18, 25, 18, 18); side.setSpacing(7)
        brand = QHBoxLayout(); logo = QLabel(); logo.setPixmap(icon('vault', size=36).pixmap(36, 36)); brand.addWidget(logo)
        brand_text = QVBoxLayout(); brand_text.setSpacing(0); brand_text.addWidget(label('Codex Backup', 'Brand')); brand_text.addWidget(label('Suas conversas, preservadas.', 'Muted'))
        brand.addLayout(brand_text); side.addLayout(brand); side.addSpacing(38)
        self.nav = []
        for title, symbol in [('Dashboard', 'home'), ('Conversas', 'chat'), ('Backup', 'layers'), ('Nuvem', 'cloud'), ('Restaurar', 'restore'), ('Histórico', 'history'), ('Configurações', 'settings')]:
            index = len(self.nav)
            item = QPushButton('  ' + title); item.setObjectName('Nav'); item.setIcon(icon(symbol, size=21)); item.setIconSize(QSize(21, 21)); item.setCheckable(True)
            item.setCursor(Qt.CursorShape.PointingHandCursor); item.clicked.connect(lambda checked=False, i=index: self.navigate(i))
            side.addWidget(item); self.nav.append(item)
        side.addStretch()
        storage = QFrame(); storage.setObjectName('Card'); sl = QVBoxLayout(storage); sl.setContentsMargins(14, 15, 14, 15); sl.setSpacing(10)
        heading = QHBoxLayout(); storage_icon = QLabel(); storage_icon.setPixmap(icon('database', size=17).pixmap(17, 17)); heading.addWidget(storage_icon); heading.addWidget(label('Armazenamento', size=10, bold=True)); sl.addLayout(heading)
        self.storage_progress = QProgressBar(); self.storage_progress.setTextVisible(False); sl.addWidget(self.storage_progress)
        self.storage_label = label('Nenhum backup ainda', 'Muted'); sl.addWidget(self.storage_label); side.addWidget(storage)
        side.addSpacing(12); side.addWidget(label('Local · aplicativo independente', 'Muted'))
        side.addWidget(label('Versão ' + APP_VERSION, 'Muted')); shell.addWidget(sidebar)
        body = QVBoxLayout(); body.setContentsMargins(28, 20, 28, 16); body.setSpacing(16); shell.addLayout(body, 1)
        breadcrumb = QHBoxLayout(); breadcrumb_icon = QLabel(); breadcrumb_icon.setPixmap(icon('home', size=18).pixmap(18, 18)); breadcrumb.addWidget(breadcrumb_icon)
        self.breadcrumb = label('Dashboard', size=11); breadcrumb.addWidget(self.breadcrumb); breadcrumb.addStretch()
        self.source_chip = label('PERFIL LOCAL', 'Pill'); breadcrumb.addWidget(self.source_chip)
        self.refresh_button = tool('refresh', 'Atualizar conversas · F5', self.refresh); breadcrumb.addWidget(self.refresh_button)
        body.addLayout(breadcrumb)
        self.pages = QStackedWidget(); body.addWidget(self.pages, 1)
        self.dashboard = self.make_dashboard(); self.pages.addWidget(self.dashboard)
        self.backup_page = self.make_backups(); self.pages.addWidget(self.backup_page)
        self.cloud_page = self.make_cloud(); self.pages.addWidget(self.cloud_page)
        self.restore_page = self.make_restore(); self.pages.addWidget(self.restore_page)
        self.history_page = self.make_history(); self.pages.addWidget(self.history_page)
        self.settings_page = self.make_settings(); self.pages.addWidget(self.settings_page)
        status = QHBoxLayout(); self.activity = label('Preparando o catálogo…', 'Muted'); status.addWidget(self.activity, 1)
        self.activity_bar = QProgressBar(); self.activity_bar.setFixedWidth(120); self.activity_bar.setRange(0, 0); self.activity_bar.hide(); status.addWidget(self.activity_bar)
        body.addLayout(status)
        self.navigate(0)

    def make_dashboard(self):
        page = QWidget(); layout = QVBoxLayout(page); layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(18)
        welcome = QFrame(); welcome.setObjectName('Welcome'); wl = QHBoxLayout(welcome); wl.setContentsMargins(24, 21, 26, 21)
        texts = QVBoxLayout(); texts.setSpacing(8); texts.addWidget(label('Bem-vindo ao Codex Backup', 'WelcomeTitle'))
        texts.addWidget(label('Faça backup e restaure suas conversas completas, com continuações e imagens.', 'Subtitle'))
        wl.addLayout(texts, 1); emblem = QLabel(); emblem.setPixmap(icon('vault', '#202020', 66).pixmap(66, 66)); wl.addWidget(emblem); layout.addWidget(welcome)
        stats = QHBoxLayout(); stats.setSpacing(13); self.stat_values = []
        for name, symbol in [('Conversas', 'chat'), ('Arquivos', 'layers'), ('Tamanho', 'database')]:
            card = QFrame(); card.setObjectName('Card'); row = QHBoxLayout(card); row.setContentsMargins(18, 18, 18, 18); row.setSpacing(16)
            image = QLabel(); image.setPixmap(icon(symbol, size=32).pixmap(32, 32)); row.addWidget(image)
            values = QVBoxLayout(); values.setSpacing(1); value = label('—', 'StatValue'); values.addWidget(value); values.addWidget(label(name, 'Muted')); row.addLayout(values, 1)
            self.stat_values.append(value); stats.addWidget(card, 1)
        cloud = QFrame(); cloud.setObjectName('Card'); cloud_layout = QHBoxLayout(cloud); cloud_layout.setContentsMargins(15, 16, 15, 16)
        cloud_icon = QLabel(); cloud_icon.setPixmap(icon('cloud', '#6d7770', 31).pixmap(31, 31)); cloud_layout.addWidget(cloud_icon)
        cloud_text = QVBoxLayout(); cloud_text.addWidget(label('Nuvem', size=11, bold=True)); cloud_text.addWidget(label('Google Drive e GitHub', 'Muted')); cloud_layout.addLayout(cloud_text)
        cloud_layout.addWidget(tool('arrow', 'Abrir Nuvem', lambda: self.navigate(3))); stats.addWidget(cloud, 1); layout.addLayout(stats)
        toolbar = QHBoxLayout(); segment = QFrame(); segment.setObjectName('Segmented'); segments = QHBoxLayout(segment); segments.setContentsMargins(3, 3, 3, 3); segments.setSpacing(1)
        self.tab_chats = button('Conversas', 'chat'); self.tab_chats.setObjectName('Segment'); self.tab_chats.setCheckable(True); self.tab_chats.setChecked(True)
        self.tab_chats.clicked.connect(lambda: self.navigate(1)); segments.addWidget(self.tab_chats)
        self.tab_chats.setIcon(icon('chat', '#ffffff', 19))
        for text, symbol, target in [('Backups', 'layers', 2), ('Restauração', 'restore', 4)]:
            tab = button(text, symbol, callback=lambda checked=False, i=target: self.navigate(i)); tab.setObjectName('Segment'); segments.addWidget(tab)
        toolbar.addWidget(segment); toolbar.addStretch()
        self.search = QLineEdit(); self.search.setPlaceholderText('Buscar conversa…'); self.search.addAction(icon('search', '#96968e', 17), QLineEdit.ActionPosition.LeadingPosition); self.search.setMinimumWidth(210)
        self.search.textChanged.connect(self.fill_chats); toolbar.addWidget(self.search)
        self.filter = QComboBox(); self.filter.addItems(['Todas', 'Ativas', 'Arquivadas']); self.filter.currentTextChanged.connect(self.fill_chats); toolbar.addWidget(self.filter)
        self.list_toggle = tool('list', 'Exibir em lista', lambda: self.change_view(False)); self.list_toggle.setCheckable(True); self.list_toggle.setChecked(True); self.list_toggle.setIcon(icon('list', '#ffffff', 19))
        self.grid_toggle = tool('grid', 'Exibir em cartões', lambda: self.change_view(True)); self.grid_toggle.setCheckable(True)
        toolbar.addWidget(self.list_toggle); toolbar.addWidget(self.grid_toggle); layout.addLayout(toolbar)
        self.chat_stack = QStackedWidget(); layout.addWidget(self.chat_stack, 1)
        self.table = QTableWidget(0, 6); self.table.setHorizontalHeaderLabels(['', 'Nome da conversa', 'Mensagens', 'Última atualização', 'Tamanho', 'Ações'])
        header = CheckHeader(self.table); self.table.setHorizontalHeader(header); header.toggled.connect(self.select_all)
        self.table.setHorizontalHeaderLabels(['', 'Nome da conversa', 'Mensagens', 'Última atualização', 'Tamanho', 'Ações'])
        self.table.verticalHeader().hide(); self.table.setShowGrid(False); self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for col, width in [(0, 43), (2, 100), (3, 165), (4, 90), (5, 113)]:
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed); self.table.setColumnWidth(col, width)
        self.table.cellDoubleClicked.connect(lambda row, column: self.preview_chat(self.visible_chats[row]) if row < len(self.visible_chats) else None)
        self.chat_stack.addWidget(self.table)
        self.grid_scroll = QScrollArea(); self.grid_scroll.setWidgetResizable(True); self.grid_scroll.setFrameShape(QFrame.Shape.NoFrame); self.grid_scroll.setStyleSheet('QScrollArea{background:white;}')
        self.grid_content = QWidget(); self.grid_layout = QGridLayout(self.grid_content); self.grid_layout.setContentsMargins(0, 0, 0, 0); self.grid_layout.setSpacing(14); self.grid_scroll.setWidget(self.grid_content); self.chat_stack.addWidget(self.grid_scroll)
        footer = QHBoxLayout(); self.selection_label = label('Selecione conversas para criar um backup', size=10); footer.addWidget(self.selection_label, 1)
        self.cloud_button = button('Nuvem', 'cloud', callback=lambda: self.navigate(3))
        self.backup_button = button('Criar backup', 'layers', callback=self.backup_selected)
        self.restore_button = button('Restaurar backup', 'restore', primary=True, callback=self.choose_restore)
        footer.addWidget(self.cloud_button); footer.addWidget(self.backup_button); footer.addWidget(self.restore_button); layout.addLayout(footer)
        return page

    def page_layout(self, title, subtitle):
        page = QWidget(); layout = QVBoxLayout(page); layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(16)
        layout.addWidget(label(title, 'PageTitle')); text = label(subtitle, 'Subtitle'); text.setWordWrap(True); layout.addWidget(text)
        return page, layout

    def make_backups(self):
        page, layout = self.page_layout('Seus backups', 'Conversas, continuações, imagens e, quando escolhidas, pastas dos projetos no mesmo pacote.')
        actions = QHBoxLayout(); actions.addWidget(button('Novo backup', 'plus', True, self.backup_selected)); actions.addWidget(button('Abrir pasta', 'folder', callback=self.open_backup_folder)); actions.addStretch(); actions.addWidget(button('Adicionar backup', 'folder', callback=self.open_backup_file)); layout.addLayout(actions)
        self.backup_table = QTableWidget(0, 5); self.backup_table.setHorizontalHeaderLabels(['Arquivo', 'Criado em', 'Conversas', 'Tamanho', 'Ações']); self.style_table(self.backup_table)
        self.backup_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i, width in [(1, 175), (2, 110), (3, 110), (4, 145)]: self.backup_table.setColumnWidth(i, width)
        layout.addWidget(self.backup_table, 1)
        layout.addWidget(label('A verificação confere o manifesto, os arquivos e seus hashes. A abertura no Codex é conferida após restaurar.', 'Muted'))
        return page

    def make_cloud(self):
        browser = QFrame()
        browser.setObjectName('CloudBrowser')
        layout = QVBoxLayout(browser)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)

        strip = QFrame()
        strip.setObjectName('CloudTabStrip')
        tab_row = QHBoxLayout(strip)
        tab_row.setContentsMargins(13, 8, 13, 0)
        self.cloud_tabs = QTabBar()
        self.cloud_tabs.setObjectName('CloudTabs')
        self.cloud_tabs.setAccessibleName('Abas da página Nuvem')
        self.cloud_tabs.setDocumentMode(True)
        self.cloud_tabs.setDrawBase(False)
        self.cloud_tabs.setExpanding(False)
        self.cloud_tabs.setIconSize(QSize(16, 16))
        self.cloud_tabs.setElideMode(Qt.TextElideMode.ElideNone)
        self.cloud_tabs.setUsesScrollButtons(True)
        self.cloud_tabs.setSelectionBehaviorOnRemove(QTabBar.SelectionBehavior.SelectPreviousTab)
        for name, symbol, _ in CLOUD_TABS:
            self.cloud_tabs.addTab(icon(symbol, '#356456', 16), name)
        tab_row.addWidget(self.cloud_tabs, 0, Qt.AlignmentFlag.AlignBottom)
        services = self.make_cloud_services_button()
        services.setContentsMargins(0, 0, 0, 3)
        tab_row.addWidget(services, 0, Qt.AlignmentFlag.AlignVCenter)
        tab_row.addStretch()
        layout.addWidget(strip)

        toolbar = QFrame()
        toolbar.setObjectName('CloudToolbar')
        toolbar_row = QHBoxLayout(toolbar)
        toolbar_row.setContentsMargins(13, 8, 13, 8)
        self.cloud_back = tool('left', 'Voltar', self.go_back_in_cloud)
        self.cloud_back.setAccessibleName('Voltar')
        toolbar_row.addWidget(self.cloud_back)
        self.cloud_forward = tool('arrow', 'Avançar', self.go_forward_in_cloud)
        self.cloud_reload = tool('refresh', 'Atualizar página', lambda: self.current_cloud_view().reload())
        toolbar_row.addWidget(self.cloud_forward)
        toolbar_row.addWidget(self.cloud_reload)
        home = tool('home', 'Página inicial', self.show_cloud_start)
        home.setAccessibleName('Página inicial')
        toolbar_row.addWidget(home)
        self.cloud_location = QLineEdit()
        self.cloud_location.setObjectName('CloudLocation')
        self.cloud_location.setAccessibleName('Barra de endereço e pesquisa')
        self.cloud_location.setPlaceholderText('Pesquisar na web ou digitar um endereço')
        self.cloud_location.addAction(icon('search', '#526d63', 16), QLineEdit.ActionPosition.LeadingPosition)
        self.cloud_location.returnPressed.connect(lambda: self.submit_cloud_input(self.cloud_location))
        toolbar_row.addWidget(self.cloud_location, 1)
        address_shortcut = QShortcut(QKeySequence('Ctrl+L'), browser)
        address_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        address_shortcut.activated.connect(self.focus_cloud_location)
        self.cloud_external = tool('export', 'Abrir serviço no navegador padrão', self.open_cloud_externally)
        self.cloud_external.setAccessibleName('Abrir serviço no navegador padrão')
        toolbar_row.addWidget(self.cloud_external)
        layout.addWidget(toolbar)

        self.cloud_web_note = label('', 'CloudQuiet')
        self.cloud_web_note.setWordWrap(True)
        self.cloud_web_note.setContentsMargins(15, 6, 15, 6)
        self.cloud_web_note.hide()
        layout.addWidget(self.cloud_web_note)
        self.cloud_sections = QStackedWidget()
        self.cloud_profile = None
        self.cloud_web_pages = {}
        self.cloud_search_pages = QStackedWidget()
        self.cloud_start = self.make_cloud_start()
        self.cloud_search_pages.addWidget(self.cloud_start)
        self.cloud_sections.addWidget(self.cloud_search_pages)
        for index in range(1, len(CLOUD_TABS)):
            placeholder = QWidget()
            web_layout = QVBoxLayout(placeholder)
            web_layout.setContentsMargins(0, 0, 0, 0)
            self.cloud_sections.addWidget(placeholder)
            self.cloud_web_pages[index] = placeholder
        layout.addWidget(self.cloud_sections, 1)
        self.cloud_tabs.currentChanged.connect(self.show_cloud_section)
        return browser

    def make_cloud_services_button(self):
        services = QToolButton()
        services.setObjectName('CloudServices')
        services.setText('Mais serviços')
        services.setAccessibleName('Mais serviços de armazenamento e transferência')
        services.setIcon(icon('plus', '#356456', 15))
        services.setIconSize(QSize(15, 15))
        services.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        services.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        services.setCursor(Qt.CursorShape.PointingHandCursor)
        menu = QMenu(services)
        for group, symbol, entries in CLOUD_SERVICES:
            section = menu.addMenu(icon(symbol, '#356456', 16), group)
            for name, url in entries:
                action = section.addAction(name)
                action.triggered.connect(lambda checked=False, service=name, address=url: self.open_cloud_service(service, address))
        services.setMenu(menu)
        return services

    def show_cloud_section(self, index):
        if index == 0:
            self.cloud_sections.setCurrentWidget(self.cloud_search_pages)
        elif index in self.cloud_web_pages:
            placeholder = self.cloud_web_pages[index]
            self.cloud_sections.setCurrentWidget(placeholder)
            if placeholder.layout().count() == 0:
                view = self.make_cloud_view(placeholder)
                view.service_url = QUrl(CLOUD_TABS[index][2])
                placeholder.layout().addWidget(view)
                view.load(view.service_url)
        else:
            view = self.cloud_tabs.tabData(index)
            if view is not None:
                self.cloud_sections.setCurrentWidget(view)
        self.update_cloud_address(force=True)

    def make_cloud_start(self):
        page = QFrame()
        page.setObjectName('CloudStart')
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(15)
        layout.addStretch(2)

        mark = QLabel()
        mark.setObjectName('CloudStartIcon')
        mark.setFixedSize(58, 58)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setPixmap(icon('search', '#216451', 29).pixmap(29, 29))
        layout.addWidget(mark, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(label('Pesquisar na web', 'CloudStartTitle'), 0, Qt.AlignmentFlag.AlignHCenter)

        form = QWidget()
        form.setMaximumWidth(650)
        row = QHBoxLayout(form)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.cloud_search = QLineEdit()
        self.cloud_search.setObjectName('CloudSearch')
        self.cloud_search.setAccessibleName('Pesquisar na web ou digitar um endereço')
        self.cloud_search.setPlaceholderText('Pesquise no Google ou digite um endereço')
        self.cloud_search.setClearButtonEnabled(True)
        self.cloud_search.returnPressed.connect(lambda: self.submit_cloud_input(self.cloud_search))
        row.addWidget(self.cloud_search, 1)
        search = button('Pesquisar', primary=True, callback=lambda: self.submit_cloud_input(self.cloud_search))
        search.setObjectName('CloudSearchSubmit')
        row.addWidget(search)
        center = QHBoxLayout()
        center.addStretch(1)
        center.addWidget(form, 12)
        center.addStretch(1)
        layout.addLayout(center)
        layout.addStretch(3)
        return page

    def focus_cloud_location(self):
        self.cloud_location.setFocus()
        self.cloud_location.selectAll()

    def show_cloud_start(self):
        self.cloud_search_pages.setCurrentWidget(self.cloud_start)
        self.cloud_tabs.setCurrentIndex(0)
        self.cloud_search.setFocus()
        self.update_cloud_address(force=True)

    def submit_cloud_input(self, field):
        try:
            url = browser_input_url(field.text())
        except ValueError as error:
            self.cloud_web_note.setText(str(error))
            self.cloud_web_note.show()
            return
        if url.isEmpty():
            return

        view = self.current_cloud_view()
        if view is None:
            view = self.cloud_search_pages.findChild(CloudView)
            if view is None:
                view = self.make_cloud_view(self.cloud_search_pages)
                self.cloud_search_pages.addWidget(view)
            self.cloud_search_pages.setCurrentWidget(view)
        view.service_url = url
        view.load(url)
        view.setFocus()
        self.update_cloud_address(force=True)

    def go_back_in_cloud(self):
        view = self.current_cloud_view()
        if view and view.history().canGoBack():
            view.back()
        elif view and self.cloud_tabs.currentIndex() == 0:
            self.show_cloud_start()

    def go_forward_in_cloud(self):
        view = self.current_cloud_view()
        if view and view.history().canGoForward():
            view.forward()
        elif self.cloud_tabs.currentIndex() == 0 and self.cloud_search_pages.count() > 1:
            self.cloud_search_pages.setCurrentIndex(1)
            self.update_cloud_address(force=True)

    def make_cloud_view(self, parent):
        if self.cloud_profile is None:
            self.cloud_profile = browser_profile(app_data() / 'cloud-browser', self)
            self.cloud_profile.downloadRequested.connect(lambda request: save_web_download(request, self, self.activity))
        view = CloudView(self.cloud_profile, parent)
        view.load_failed = False
        view.urlChanged.connect(lambda: self.update_cloud_address())
        view.loadStarted.connect(lambda: self.cloud_load_result(view, True))
        view.loadFinished.connect(lambda ok: self.cloud_load_result(view, ok))
        view.page().newWindowRequested.connect(lambda request: self.open_cloud_popup(view, request))
        return view

    def current_cloud_view(self):
        current = self.cloud_sections.currentWidget()
        if current is self.cloud_search_pages:
            current = self.cloud_search_pages.currentWidget()
        return current if isinstance(current, CloudView) else current.findChild(CloudView)

    def cloud_load_result(self, view, ok):
        view.load_failed = not ok
        if view is self.current_cloud_view():
            self.update_cloud_address()

    def update_cloud_address(self, force=False):
        view = self.current_cloud_view()
        search_tab = self.cloud_tabs.currentIndex() == 0
        self.cloud_back.setEnabled(bool(view and (search_tab or view.history().canGoBack())))
        self.cloud_forward.setEnabled(view.history().canGoForward() if view else search_tab and self.cloud_search_pages.count() > 1)
        self.cloud_reload.setEnabled(view is not None)
        self.cloud_external.setEnabled(view is not None)
        address = ''
        message = ''
        if view:
            url = view.url()
            address = url.toDisplayString() if url.host() else view.service_url.toDisplayString()
            if url.host() == 'accounts.google.com':
                message = 'Se o Google bloquear o login nesta aba, use o botão para abrir o serviço no navegador padrão.'
            elif view.load_failed:
                message = 'A página não carregou. Atualize a aba para tentar de novo.'
        if force or not self.cloud_location.hasFocus():
            self.cloud_location.setText(address)
        self.cloud_web_note.setText(message)
        self.cloud_web_note.setVisible(bool(message))

    def open_cloud_externally(self):
        view = self.current_cloud_view()
        if view and not QDesktopServices.openUrl(view.service_url):
            self.cloud_web_note.setText('O Windows não conseguiu abrir o navegador padrão.')
            self.cloud_web_note.show()

    def open_cloud_service(self, name, url):
        for index in range(len(CLOUD_TABS), self.cloud_tabs.count()):
            if self.cloud_tabs.tabData(index).property('cloudService') == url:
                self.cloud_tabs.setCurrentIndex(index)
                return
        view = self.make_cloud_view(self.cloud_sections)
        view.setProperty('cloudService', url)
        view.service_url = QUrl(url)
        self.add_cloud_tab(name, view)
        view.load(view.service_url)

    def open_cloud_popup(self, opener, request):
        popup_count = sum(not self.cloud_tabs.tabData(index).property('cloudService')
                          for index in range(len(CLOUD_TABS), self.cloud_tabs.count()))
        if popup_count >= 5:
            return
        url = request.requestedUrl()
        if not url.isEmpty() and url.scheme() != 'https' and url.toString() != 'about:blank':
            return
        view = self.make_cloud_view(self.cloud_sections)
        view.service_url = opener.service_url
        view.urlChanged.connect(lambda url: self.rename_cloud_popup(view, url))
        self.add_cloud_tab('Nova aba', view)
        request.openIn(view.page())

    def add_cloud_tab(self, name, view):
        self.cloud_sections.addWidget(view)
        index = self.cloud_tabs.addTab(name)
        self.cloud_tabs.setTabData(index, view)
        close = QToolButton()
        close.setText('×')
        close.setToolTip('Fechar aba')
        close.setAccessibleName('Fechar aba')
        close.clicked.connect(lambda: self.close_cloud_popup(view))
        self.cloud_tabs.setTabButton(index, QTabBar.ButtonPosition.RightSide, close)
        view.page().windowCloseRequested.connect(lambda: self.close_cloud_popup(view))
        self.cloud_tabs.setCurrentIndex(index)

    def rename_cloud_popup(self, view, url):
        for index in range(len(CLOUD_TABS), self.cloud_tabs.count()):
            if self.cloud_tabs.tabData(index) is view:
                self.cloud_tabs.setTabText(index, url.host() or 'Nova aba')
                return

    def close_cloud_popup(self, view):
        for index in range(len(CLOUD_TABS), self.cloud_tabs.count()):
            if self.cloud_tabs.tabData(index) is view:
                self.cloud_tabs.removeTab(index)
                self.cloud_sections.removeWidget(view)
                view.deleteLater()
                return

    def make_restore(self):
        page, layout = self.page_layout('Restaurar backup', 'Escolha um backup e confira o destino neste usuário do Windows.')
        source_card = QFrame()
        source_card.setObjectName('Card')
        source_row = QHBoxLayout(source_card)
        source_row.setContentsMargins(18, 16, 18, 16)
        source_row.setSpacing(14)
        image = QLabel()
        image.setPixmap(icon('restore', '#686861', 26).pixmap(26, 26))
        source_row.addWidget(image)
        source_text = QVBoxLayout()
        source_text.setSpacing(5)
        self.restore_filename = label('Nenhum backup selecionado', size=13, bold=True)
        self.restore_filename.setWordWrap(True)
        self.restore_summary = label('Selecione um arquivo .cvault para começar.', 'Subtitle')
        self.restore_summary.setWordWrap(True)
        source_text.addWidget(self.restore_filename)
        source_text.addWidget(self.restore_summary)
        source_row.addLayout(source_text, 1)
        source_row.addWidget(button('Escolher backup', 'folder', callback=self.choose_restore))
        layout.addWidget(source_card)

        self.restore_details = QWidget()
        details = QVBoxLayout(self.restore_details)
        details.setContentsMargins(0, 0, 0, 0)
        details.setSpacing(14)
        destinations = QFrame()
        destinations.setObjectName('Card')
        destination_box = QVBoxLayout(destinations)
        destination_box.setContentsMargins(18, 14, 18, 14)
        destination_box.setSpacing(10)
        destination_box.addWidget(label('Destinos', size=12, bold=True))
        for title, attr, initial, choose in (
            ('Conversas', 'restore_target', default_home(), self.choose_target),
            ('Projetos', 'projects_target', documents_folder(), self.choose_projects_target),
        ):
            line = QWidget()
            row = QHBoxLayout(line)
            row.setContentsMargins(0, 0, 0, 0)
            caption = label(title)
            caption.setFixedWidth(84)
            field = QLineEdit(str(initial))
            field.setAccessibleName('Destino de ' + title.lower())
            change = button('Alterar', 'folder', callback=choose)
            change.setAccessibleName('Alterar destino de ' + title.lower())
            row.addWidget(caption)
            row.addWidget(field, 1)
            row.addWidget(change)
            setattr(self, attr, field)
            if attr == 'projects_target':
                self.projects_row = line
            destination_box.addWidget(line)
        self.projects_summary = label('', 'Muted')
        self.projects_summary.setWordWrap(True)
        destination_box.addWidget(self.projects_summary)
        details.addWidget(destinations)

        self.restore_table = QTableWidget(0, 3)
        self.restore_table.setHorizontalHeaderLabels(['Conversa', 'Mensagens', 'Situação'])
        self.style_table(self.restore_table)
        self.restore_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.restore_table.setColumnWidth(1, 108)
        self.restore_table.setColumnWidth(2, 210)
        details.addWidget(self.restore_table, 1)

        options = button('Mais opções', 'more')
        options.setObjectName('RestoreOptions')
        menu = QMenu(options)
        menu.addAction('Ver conteúdo do backup', self.preview_backup)
        menu.addSeparator()
        self.projects_check = menu.addAction('Conferir pastas e conflitos', self.prepare_projects)
        self.projects_apply = menu.addAction('Restaurar somente pastas dos projetos', self.apply_projects)
        menu.addSeparator()
        self.cwd_button = menu.addAction('Ajustar pastas dos chats existentes', self.prepare_workspace_repair)
        self.links_button = menu.addAction('Corrigir links dos chats existentes', self.apply_link_repair)
        options.setMenu(menu)
        actions = QHBoxLayout()
        actions.addWidget(options)
        actions.addStretch()
        self.plan_button = button('Conferir compatibilidade', 'shield', callback=self.prepare_restore)
        self.apply_button = button('Restaurar neste Codex', 'restore', True, self.apply_restore)
        self.apply_button.setEnabled(False)
        actions.addWidget(self.plan_button)
        actions.addWidget(self.apply_button)
        details.addLayout(actions)
        details.addWidget(label('Feche o Codex antes de restaurar.', 'Muted'))
        self.restore_target.textChanged.connect(lambda _: self.apply_button.setEnabled(False))
        self.projects_target.textChanged.connect(self.invalidate_projects)
        layout.addWidget(self.restore_details, 1)
        self.restore_empty_space = QWidget()
        layout.addWidget(self.restore_empty_space, 1)
        self.restore_details.hide()
        return page

    def make_history(self):
        page, layout = self.page_layout('Histórico do Codex Backup', 'Acompanhe as cópias, verificações e restaurações feitas por este aplicativo.')
        self.history_table = QTableWidget(0, 4); self.history_table.setHorizontalHeaderLabels(['Data', 'Operação', 'Detalhe', 'Situação']); self.style_table(self.history_table); self.history_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch); self.history_table.setColumnWidth(0, 175); self.history_table.setColumnWidth(1, 160); self.history_table.setColumnWidth(3, 155); layout.addWidget(self.history_table, 1); self.fill_history(); return page

    def make_settings(self):
        page, layout = self.page_layout('Configurações', 'Defina de onde ler suas conversas e onde guardar as cópias.')
        card = QFrame(); card.setObjectName('Card'); form = QVBoxLayout(card); form.setContentsMargins(25, 25, 25, 25); form.setSpacing(12)
        form.addWidget(label('Pasta de dados do Codex', size=11, bold=True)); row = QHBoxLayout(); self.source_edit = QLineEdit(str(self.source)); self.source_edit.setReadOnly(True); row.addWidget(self.source_edit, 1); row.addWidget(button('Escolher pasta', 'folder', callback=self.choose_source)); form.addLayout(row)
        form.addSpacing(10); form.addWidget(label('Pasta dos backups', size=11, bold=True)); row = QHBoxLayout(); self.backup_edit = QLineEdit(str(self.backup_dir)); self.backup_edit.setReadOnly(True); row.addWidget(self.backup_edit, 1); row.addWidget(button('Alterar pasta', 'folder', callback=self.choose_backup_dir)); form.addLayout(row)
        form.addSpacing(10); note = label('O backup das conversas não inclui credenciais de login. Para levar os arquivos de trabalho, marque Incluir também as pastas dos projetos ao criar o backup.', 'Muted'); note.setWordWrap(True); form.addWidget(note)
        layout.addWidget(card)
        about = QFrame(); about.setObjectName('Card'); al = QVBoxLayout(about); al.setContentsMargins(25, 22, 25, 22); al.addWidget(label('Codex Backup ' + APP_VERSION, size=12, bold=True)); description = label('Aplicativo independente para preservar e conferir conversas locais do Codex.', 'Subtitle'); description.setWordWrap(True); al.addWidget(description); al.addWidget(button('Abrir relatórios locais', 'folder', callback=lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(app_data())))), 0, Qt.AlignmentFlag.AlignLeft); layout.addWidget(about); layout.addStretch(); return page

    def style_table(self, table):
        table.verticalHeader().hide(); table.setShowGrid(False); table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); table.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def navigate(self, index):
        for i, item in enumerate(self.nav): item.setChecked(i == index)
        self.breadcrumb.setText(['Dashboard', 'Conversas', 'Backup', 'Nuvem', 'Restaurar', 'Histórico', 'Configurações'][index])
        self.pages.setCurrentIndex([0, 0, 1, 2, 3, 4, 5][index])
        if index == 2: self.fill_backups()
        if index == 3: self.show_cloud_section(self.cloud_tabs.currentIndex())
        if index == 5: self.fill_history()

    def work(self, function, done, description):
        if self.busy:
            return
        self.busy = True; self.activity.setText(description); self.activity_bar.show()
        self.refresh_button.setEnabled(False); self.backup_button.setEnabled(False); self.cloud_button.setEnabled(False); self.apply_button.setEnabled(False)
        task = Task(function); self.tasks.append(task)
        def finish(result):
            self.busy = False; self.activity_bar.hide(); self.refresh_button.setEnabled(True); self.backup_button.setEnabled(True); self.cloud_button.setEnabled(True)
            self.tasks.remove(task); self.activity.setText('Tudo pronto')
            done(result)
        def fail(message):
            self.busy = False; self.activity_bar.hide(); self.refresh_button.setEnabled(True); self.backup_button.setEnabled(True); self.cloud_button.setEnabled(True)
            self.tasks.remove(task); self.activity.setText('Operação interrompida · confira o aviso')
            QMessageBox.warning(self, 'Codex Backup', message)
        task.signals.done.connect(finish); task.signals.error.connect(fail); task.signals.progress.connect(self.activity.setText); self.pool.start(task)

    def refresh(self):
        source = self.source
        def load(progress):
            if not source.is_dir(): raise VaultError('Não encontrei essa pasta do Codex. Escolha a pasta correta em Configurações.')
            catalog = Catalog(source); catalog.scan(progress); return catalog
        def loaded(catalog):
            self.catalog = catalog; self.selected &= {c.id for c in catalog.chats}; self.fill_chats(); self.fill_backups()
            self.source_chip.setText('PERFIL LOCAL · ' + self.source.parent.name.upper())
            self.activity.setText('%s conversas lidas · até %s' % (len(catalog.chats), date_text(max((c.last_timestamp for c in catalog.chats), default=''))))
        self.work(load, loaded, 'Lendo conversas e continuações…')

    def filtered(self):
        if not self.catalog: return []
        text = self.search.text().casefold().strip(); mode = self.filter.currentText()
        return [c for c in self.catalog.chats if (mode != 'Ativas' or not c.archived) and (mode != 'Arquivadas' or c.archived)
                and (not text or text in c.title.casefold() or text in c.last_message.casefold())]

    def fill_chats(self):
        if not hasattr(self, 'table'): return
        self.visible_chats = self.filtered(); self.table.setRowCount(len(self.visible_chats))
        for row, chat in enumerate(self.visible_chats):
            self.table.setRowHeight(row, 65)
            wrap = QWidget(); check_layout = QHBoxLayout(wrap); check_layout.setContentsMargins(14, 0, 0, 0)
            check = QCheckBox(); check.setChecked(chat.id in self.selected); check.setAccessibleName('Selecionar ' + chat.title); check.stateChanged.connect(lambda state, c=chat: self.toggle_chat(c, state)); check_layout.addWidget(check); self.table.setCellWidget(row, 0, wrap)
            name = QWidget(); name_layout = QHBoxLayout(name); name_layout.setContentsMargins(9, 4, 10, 4); name_layout.setSpacing(12)
            emblem = QLabel(); emblem.setPixmap(icon('vault', '#353535', 23).pixmap(23, 23)); name_layout.addWidget(emblem)
            text_layout = QVBoxLayout(); text_layout.setSpacing(3); title = label(chat.title, size=10, bold=True); title.setToolTip(chat.title); title.setMaximumWidth(420); text_layout.addWidget(title)
            status = ('Arquivada' if chat.archived else 'Ativa') + (' · %s imagens' % chat.images if chat.images else '')
            text_layout.addWidget(label(status if not chat.warning else 'Conferência necessária', 'Muted')); name_layout.addLayout(text_layout, 1); self.table.setCellWidget(row, 1, name)
            for col, text in [(2, str(chat.messages)), (3, date_text(chat.updated)), (4, human_size(chat.size))]:
                item = QTableWidgetItem(text); item.setForeground(QColor('#666661')); self.table.setItem(row, col, item)
            actions = QWidget(); actions_layout = QHBoxLayout(actions); actions_layout.setContentsMargins(0, 0, 0, 0); actions_layout.setSpacing(1)
            actions_layout.addWidget(tool('eye', 'Abrir conversa completa', lambda checked=False, c=chat: self.preview_chat(c)))
            actions_layout.addWidget(tool('download', 'Criar backup desta conversa', lambda checked=False, c=chat: self.backup_ids({c.id})))
            more = tool('more', 'Mais opções'); more.clicked.connect(lambda checked=False, c=chat, w=more: self.chat_menu(c, w)); actions_layout.addWidget(more); self.table.setCellWidget(row, 5, actions)
        if self.catalog:
            self.stat_values[0].setText(str(len(self.catalog.chats))); self.stat_values[1].setText(str(len({p for c in self.catalog.chats for p in c.files}))); self.stat_values[2].setText(human_size(sum(c.size for c in self.catalog.chats)))
            self.tab_chats.setText('Conversas (%s)' % len(self.catalog.chats))
        self.fill_grid(); self.selection_changed()

    def fill_grid(self):
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        for index, chat in enumerate(self.visible_chats):
            card = QFrame(); card.setObjectName('Card'); layout = QVBoxLayout(card); layout.setContentsMargins(18, 18, 18, 18); layout.setSpacing(12)
            top = QHBoxLayout(); check = QCheckBox(); check.setChecked(chat.id in self.selected); check.stateChanged.connect(lambda state, c=chat: self.toggle_chat(c, state)); top.addWidget(check); top.addStretch(); emblem = QLabel(); emblem.setPixmap(icon('vault', size=25).pixmap(25, 25)); top.addWidget(emblem); layout.addLayout(top)
            title = label(chat.title, size=12, bold=True); title.setWordWrap(True); layout.addWidget(title)
            layout.addWidget(label('%s mensagens · %s' % (chat.messages, human_size(chat.size)), 'Muted')); layout.addWidget(label(date_text(chat.updated), 'Muted'))
            layout.addWidget(button('Abrir conversa', 'eye', callback=lambda checked=False, c=chat: self.preview_chat(c)))
            self.grid_layout.addWidget(card, index // 3, index % 3)
        self.grid_layout.setRowStretch(len(self.visible_chats) // 3 + 1, 1)

    def change_view(self, grid):
        self.chat_stack.setCurrentIndex(1 if grid else 0); self.list_toggle.setChecked(not grid); self.grid_toggle.setChecked(grid)
        self.list_toggle.setIcon(icon('list', '#ffffff' if not grid else '#333333', 19)); self.grid_toggle.setIcon(icon('grid', '#ffffff' if grid else '#333333', 19))

    def toggle_chat(self, chat, state):
        if state: self.selected.add(chat.id)
        else: self.selected.discard(chat.id)
        self.selection_changed()

    def select_all(self, selected):
        for chat in self.visible_chats:
            if selected: self.selected.add(chat.id)
            else: self.selected.discard(chat.id)
        self.fill_chats()

    def selection_changed(self):
        chats = [c for c in (self.catalog.chats if self.catalog else []) if c.id in self.selected]
        self.selection_label.setText('%s conversa%s selecionada%s · %s' % (len(chats), 's' if len(chats) != 1 else '', 's' if len(chats) != 1 else '', human_size(sum(c.size for c in chats))) if chats else 'Selecione as conversas que deseja preservar')
        self.backup_button.setText('Criar backup' if chats else 'Backup de todas')

    def preview_chat(self, chat):
        if chat.warning:
            QMessageBox.warning(self, 'Conversa incompleta', chat.warning); return
        Preview(self.catalog, chat, self).exec()

    def chat_menu(self, chat, widget):
        menu = QMenu(self); menu.addAction('Abrir conversa', lambda: self.preview_chat(chat)); menu.addAction('Exportar HTML com imagens', lambda: self.export_chat(chat)); menu.addAction('Abrir pasta do arquivo', lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(chat.canonical.parent)))); menu.exec(widget.mapToGlobal(widget.rect().bottomRight()))

    def export_chat(self, chat):
        preview = Preview(self.catalog, chat, self); preview.export(); preview.deleteLater()

    def backup_selected(self):
        if not self.catalog or not self.catalog.chats:
            QMessageBox.information(self, 'Nenhuma conversa', 'Escolha uma pasta com conversas em Configurações.'); return
        ids = self.selected or {chat.id for chat in self.catalog.chats}
        self.backup_ids(ids)

    def backup_ids(self, ids):
        if self.busy or not self.catalog: return
        default_project = str(documents_folder() / 'Codex')
        options = BackupOptions(self.settings.get('project_folders', [default_project]), self)
        if options.exec() != QDialog.DialogCode.Accepted: return
        project_folders = options.paths() if options.include.isChecked() else []
        if options.include.isChecked() and not project_folders:
            QMessageBox.information(self, 'Escolha uma pasta', 'Adicione as pastas que deseja incluir.'); return
        self.settings['project_folders'] = options.paths(); self.save_settings()
        folder = self.backup_dir; folder.mkdir(parents=True, exist_ok=True)
        filename = 'Codex Backup — ' + datetime.now().strftime('%Y-%m-%d %H-%M-%S') + '.cvault'
        path, _ = QFileDialog.getSaveFileName(self, 'Salvar backup completo', str(folder / filename), 'Backup Codex Backup (*.cvault)')
        if not path: return
        if not path.lower().endswith('.cvault'): path += '.cvault'
        def saved(manifest):
            missing = len(manifest.get('missing_media', []))
            self.add_history('Backup', '%s conversas · %s' % (len(manifest['chats']), Path(path).name), 'Anexos incompletos' if missing else 'Concluído')
            self.settings.setdefault('external_backups', []).append(path); self.save_settings(); self.fill_backups()
            note = '\n\n%s pastas de projetos · %s arquivos de trabalho incluídos.' % (len(manifest.get('projects', [])), sum(len(p['files']) for p in manifest.get('projects', [])))
            note += '\n\n%s referências de imagem estavam indisponíveis na origem e não puderam ser incluídas.' % missing if missing else ''
            QMessageBox.information(self, 'Backup criado · anexos incompletos' if missing else 'Backup criado e conferido', '%s conversas preservadas, com suas continuações e %s referências de imagem.\n\n%s' % (len(manifest['chats']), len(manifest['media']), path) + note)
        self.work(lambda progress: self.engine.create_backup(self.catalog, ids, path, progress, project_folders=project_folders), saved, 'Preparando backup completo…')

    def fill_backups(self):
        paths = set(self.backup_dir.glob('*.cvault')) if self.backup_dir.is_dir() else set()
        paths |= {Path(p) for p in self.settings.get('external_backups', []) if Path(p).is_file()}
        self.backups = sorted(paths, key=lambda p: p.stat().st_mtime, reverse=True)
        self.backup_table.setRowCount(len(self.backups))
        for row, path in enumerate(self.backups):
            self.backup_table.setRowHeight(row, 58)
            try:
                with zipfile.ZipFile(path) as archive: metadata = json.loads(archive.read('manifest.json'))
                count = len(metadata.get('chats', [])); created = metadata.get('created', '')
            except Exception: count = '—'; created = ''
            for column, value in enumerate([path.name, date_text(created), str(count), human_size(path.stat().st_size)]): self.backup_table.setItem(row, column, QTableWidgetItem(value))
            actions = QWidget(); layout = QHBoxLayout(actions); layout.setContentsMargins(3, 0, 3, 0)
            layout.addWidget(tool('eye', 'Ver conteúdo', lambda checked=False, p=path: self.load_backup(p, preview=True)))
            layout.addWidget(tool('shield', 'Verificar todos os arquivos', lambda checked=False, p=path: self.verify_backup(p)))
            layout.addWidget(tool('restore', 'Preparar restauração', lambda checked=False, p=path: self.load_backup(p))); self.backup_table.setCellWidget(row, 4, actions)
        stored = sum(p.stat().st_size for p in self.backups)
        self.storage_label.setText('%s em %s backup%s' % (human_size(stored), len(self.backups), 's' if len(self.backups) != 1 else ''))
        storage = QStorageInfo(str(self.backup_dir if self.backup_dir.exists() else Path.home()))
        self.storage_progress.setRange(0, 100); self.storage_progress.setValue(int(100 * (storage.bytesTotal() - storage.bytesAvailable()) / max(1, storage.bytesTotal())))
        self.storage_progress.setToolTip('Uso do disco local: %s disponíveis' % human_size(storage.bytesAvailable()))

    def verify_backup(self, path):
        def done(manifest):
            self.add_history('Verificação', path.name)
            QMessageBox.information(self, 'Backup íntegro', '%s arquivos conferidos por SHA-256.\n%s conversas no pacote.' % (len(manifest['files']), len(manifest['chats'])))
        self.work(lambda progress: self.engine.verify_backup(path, progress), done, 'Conferindo integridade…')

    def open_backup_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Abrir backup', str(self.backup_dir), 'Backup Codex Backup (*.cvault)')
        if path:
            self.settings.setdefault('external_backups', []).append(path); self.save_settings(); self.fill_backups(); self.load_backup(Path(path), preview=True)

    def choose_restore(self):
        self.navigate(4)
        path, _ = QFileDialog.getOpenFileName(self, 'Escolher backup para restaurar', str(self.backup_dir), 'Backup Codex Backup (*.cvault)')
        if path: self.load_backup(Path(path))

    def load_backup(self, path, preview=False):
        def loaded(manifest):
            self.current_backup = path; self.restore_manifest = manifest; self.restore_filename.setText(path.name)
            self.project_locations = {}; self.project_plan = None; self.projects_apply.setEnabled(False)
            projects = manifest.get('projects', [])
            self.restore_empty_space.hide()
            self.restore_details.show()
            self.projects_row.setVisible(bool(projects))
            self.projects_summary.setVisible(bool(projects))
            self.apply_button.setText('Restaurar projetos e conversas' if projects else 'Restaurar neste Codex')
            self.projects_check.setEnabled(bool(projects))
            self.projects_check.setVisible(bool(projects))
            self.projects_apply.setVisible(bool(projects))
            self.cwd_button.setEnabled(bool(projects))
            self.cwd_button.setVisible(bool(projects))
            self.links_button.setEnabled(bool(manifest['chats']))
            self.projects_summary.setText('Pastas incluídas: ' + ', '.join(project['name'] for project in projects) if projects else '')
            self.restore_table.setRowCount(len(manifest['chats']))
            for row, chat in enumerate(manifest['chats']):
                self.restore_table.setRowHeight(row, 44)
                for column, value in enumerate([chat['title'], str(chat['messages']), 'A conferir']): self.restore_table.setItem(row, column, QTableWidgetItem(value))
            self.restore_summary.setText('%s conversas · %s arquivos verificados' % (len(manifest['chats']), len(manifest['files'])))
            self.apply_button.setEnabled(False)
            if preview: self.preview_backup()
            else: self.navigate(4)
            if getattr(self, 'auto_workspace_repair', False):
                self.auto_workspace_repair = False; QTimer.singleShot(200, self.prepare_workspace_repair)
        self.work(lambda progress: self.engine.verify_backup(path, progress), loaded, 'Abrindo e conferindo o backup…')

    def preview_backup(self):
        if not self.current_backup:
            self.choose_restore(); return
        def loaded(result):
            catalog, manifest = result
            dialog = QDialog(self); dialog.setWindowTitle('Conversas deste backup'); dialog.resize(640, 370); layout = QVBoxLayout(dialog); layout.addWidget(label('Escolha uma conversa para conferir', size=16, bold=True))
            for chat in catalog.chats:
                layout.addWidget(button(chat.title + ' · %s mensagens' % chat.messages, 'chat', callback=lambda checked=False, c=chat: Preview(catalog, c, dialog).exec()))
            layout.addStretch(); layout.addWidget(button('Fechar', callback=dialog.accept)); dialog.exec()
        self.work(lambda progress: self.engine.extract_preview(self.current_backup, progress), loaded, 'Preparando a prévia com imagens…')

    def prepare_restore(self):
        if not self.current_backup:
            self.choose_restore(); return
        def prepared(plan):
            ids = {chat['id'] for chat in plan['incoming']}
            for row, chat in enumerate(plan['manifest']['chats']):
                self.restore_table.setItem(row, 2, QTableWidgetItem('Nova · será restaurada' if chat['id'] in ids else 'Já existe · será mantida'))
            self.restore_summary.setText('%s conversas novas e %s já existentes. Formato dos índices e das continuações compatível.' % (len(plan['incoming']), len(plan['skipped'])))
            self.apply_button.setEnabled(bool(plan['incoming'] or plan['manifest'].get('projects')))
        self.work(lambda progress: self.engine.restore_plan(self.current_backup, self.restore_target.text(), progress), prepared, 'Conferindo o destino e as continuações…')

    def apply_restore(self):
        if self.busy or not self.current_backup or not self.restore_manifest:
            return
        backup = self.current_backup
        target = self.restore_target.text()
        project_base = self.projects_target.text()
        projects = self.restore_manifest.get('projects', [])
        description = f'Perfil do Codex\n{target}\n\n'
        if projects:
            destinations = '\n'.join(str(Path(project_base) / project['name']) for project in projects)
            description += f'Pastas que serão restauradas primeiro\n{destinations}\n\n'
        response = QMessageBox.question(self, 'Restaurar neste usuário?',
            description + 'O Codex Backup guardará uma cópia dos bancos antes de adicionar as conversas. Feche o Codex antes de continuar.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
        if response != QMessageBox.StandardButton.Yes: return
        def restored(result):
            self.add_history('Restauração', '%s conversas adicionadas' % result['restored'], 'Conferir no Codex')
            message = result['message']
            if result.get('projects'):
                project_message = result['projects']['message']
                self.projects_summary.setText(project_message)
                message = project_message + '\n\n' + message
            QMessageBox.information(self, 'Dados restaurados', message + ('\n\nCópia de recuperação: ' + result['recovery'] if result.get('recovery') else ''))
            self.restore_summary.setText(message); self.apply_button.setEnabled(False)
        self.work(lambda progress: self.engine.restore(backup, target, progress, project_base=project_base, include_projects=bool(projects)),
                  restored, 'Preparando restauração protegida…')

    def invalidate_projects(self):
        self.project_plan = None; self.project_locations = {}; self.projects_apply.setEnabled(False)
        self.apply_button.setEnabled(False)

    def apply_link_repair(self):
        from vault_link_repair import repair_links

        if self.busy or not self.restore_manifest:
            return
        manifest = self.restore_manifest
        target = self.restore_target.text()
        project_base = self.projects_target.text()
        response = QMessageBox.question(
            self, 'Corrigir links neste usuário?',
            f'Perfil do Codex\n{target}\n\nPasta que recebeu os projetos\n{project_base}\n\n'
            'O ajuste usa as conversas atuais e guarda uma cópia de recuperação. Feche o Codex antes de continuar.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if response != QMessageBox.StandardButton.Yes:
            return

        def applied(result):
            self.restore_summary.setText(result['message'])
            recovery = result.get('recovery')
            QMessageBox.information(self, 'Correção de links', result['message'] + ('\n\nCópia de recuperação\n' + recovery if recovery else ''))

        self.work(lambda progress: repair_links(self.engine, manifest, target, project_base, progress),
                  applied, 'Ajustando links nas conversas existentes…')

    def prepare_workspace_repair(self):
        if not self.current_backup or not self.restore_manifest: return
        from vault_workspaces import workspace_plan, validate_choice, repair_workspaces
        target = self.restore_target.text(); base = self.projects_target.text(); manifest = self.restore_manifest
        def prepared(plan):
            dialog = QDialog(self); dialog.setWindowTitle('Ajustar pastas dos chats existentes'); dialog.resize(1100, 520)
            box = QVBoxLayout(dialog); heading = label('Perfil que será ajustado: ' + plan['target'], size=12, bold=True); heading.setWordWrap(True); box.addWidget(heading)
            note = label('Somente a pasta de trabalho dos chats selecionados será alterada. O histórico permanece intacto. Se a pasta sugerida não existir, escolha uma pasta válida dentro do projeto restaurado.', 'Subtitle'); note.setWordWrap(True); box.addWidget(note)
            table = QTableWidget(len(plan['rows']), 6); table.setHorizontalHeaderLabels(['Ajustar', 'Conversa', 'Pasta atual', 'Nova pasta', 'Situação', 'Escolher']); self.style_table(table)
            table.setColumnWidth(0, 65); table.setColumnWidth(1, 165); table.setColumnWidth(4, 195); table.setColumnWidth(5, 95)
            table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch); table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch); table.setTextElideMode(Qt.TextElideMode.ElideNone); table.setWordWrap(True)
            checks = []
            for index, row in enumerate(plan['rows']):
                table.setRowHeight(index, 100)
                check = QCheckBox(); check.setChecked(bool(row['after'])); check.setEnabled(bool(row['after'])); checks.append(check); table.setCellWidget(index, 0, check)
                for col, value in ((1,row['title']),(2,row['before']),(3,row['after'] or 'Escolha uma pasta'),(4,row['status'])):
                    item = QTableWidgetItem(value); item.setToolTip(value); table.setItem(index, col, item)
                def choose(checked=False, i=index, item_row=row, checkbox=check):
                    path = QFileDialog.getExistingDirectory(dialog, 'Escolher pasta de trabalho de ' + item_row['title'], item_row['root'] or base)
                    if not path: return
                    try: chosen = validate_choice(item_row, path)
                    except VaultError as exc:
                        QMessageBox.information(dialog, 'Pasta inválida', str(exc)); return
                    item_row['after'] = chosen; checkbox.setEnabled(True); checkbox.setChecked(True)
                    table.setItem(i, 3, QTableWidgetItem(chosen)); table.setItem(i, 4, QTableWidgetItem('Escolhida por você'))
                chooser = button('Escolher', 'folder', callback=choose); chooser.setEnabled(bool(row['root'])); table.setCellWidget(index, 5, chooser)
            box.addWidget(table, 1)
            actions = QHBoxLayout(); actions.addStretch(); actions.addWidget(button('Cancelar', callback=dialog.reject)); actions.addWidget(button('Aplicar ajustes selecionados', 'shield', True, dialog.accept)); box.addLayout(actions)
            if dialog.exec() != QDialog.DialogCode.Accepted: return
            selections = [{'id': row['id'], 'before': row['before'], 'after': row['after']} for row, check in zip(plan['rows'], checks) if check.isChecked() and row['after']]
            if not selections:
                QMessageBox.information(self, 'Nenhum ajuste selecionado', 'Escolha ao menos uma pasta válida.'); return
            def repaired(result):
                self.add_history('Pastas dos chats', '%s vínculos ajustados' % result['changed'])
                QMessageBox.information(self, 'Pastas de trabalho ajustadas', result['message'] + ('\n\nCópia de recuperação: ' + result['recovery'] if result.get('recovery') else ''))
            self.work(lambda progress: repair_workspaces(self.engine, manifest, target, base, selections), repaired, 'Guardando uma cópia e ajustando somente as pastas de trabalho…')
        self.work(lambda progress: workspace_plan(manifest, target, base), prepared, 'Conferindo os vínculos das pastas dos chats existentes…')

    def choose_projects_target(self):
        path = QFileDialog.getExistingDirectory(self, 'Escolher pasta que receberá os projetos', self.projects_target.text())
        if path: self.projects_target.setText(path)

    def prepare_projects(self):
        if not self.current_backup: return
        from vault_projects import project_plan
        def prepared(plan):
            self.project_plan = plan
            dialog = QDialog(self); dialog.setWindowTitle('Prévia das pastas dos projetos'); dialog.resize(900, 440); box = QVBoxLayout(dialog)
            box.addWidget(label('%s arquivos novos · %s idênticos · %s conflitos · %s' % (len(plan['files']), plan['identical'], len(plan['conflicts']), human_size(plan['bytes'])), size=13, bold=True))
            table = QTableWidget(len(plan['projects']), 4); table.setHorizontalHeaderLabels(['Origem', 'Destino', 'Novos', 'Idênticos']); self.style_table(table); table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch); table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            table.setTextElideMode(Qt.TextElideMode.ElideNone); table.setWordWrap(True); table.setColumnWidth(2, 70); table.setColumnWidth(3, 85)
            for row, project in enumerate(plan['projects']):
                table.setRowHeight(row, 100)
                for col, value in enumerate([project['source'], project['target'], str(project['new']), str(project['identical'])]):
                    item = QTableWidgetItem(value); item.setToolTip(value); table.setItem(row, col, item)
            box.addWidget(table)
            message = ('Restauração bloqueada. Escolha outro destino.\n' + '\n'.join(plan['conflicts'][:5])) if plan['conflicts'] else 'Arquivos diferentes nunca são substituídos. As pastas podem ser restauradas mesmo se as conversas já existirem.'
            text = label(message, 'Subtitle'); text.setWordWrap(True); box.addWidget(text); box.addWidget(button('Fechar prévia', callback=dialog.accept), 0, Qt.AlignmentFlag.AlignRight)
            self.projects_summary.setText('%s pastas · %s arquivos novos · %s conflitos. Destino: %s' % (len(plan['projects']), len(plan['files']), len(plan['conflicts']), plan['destination']))
            self.projects_apply.setEnabled(not plan['conflicts']); dialog.exec()
        self.work(lambda progress: project_plan(self.engine, self.current_backup, self.projects_target.text(), progress), prepared, 'Conferindo pastas e arquivos existentes…')

    def apply_projects(self):
        if not self.project_plan or self.project_plan['conflicts']: return
        locations = '\n'.join(p['target'] for p in self.project_plan['projects'])
        reply = QMessageBox.question(self, 'Restaurar pastas dos projetos?', 'Destinos:\n' + locations + '\n\nFeche o Codex. Os arquivos novos serão adicionados; arquivos diferentes bloqueiam a operação.\n\nDepois, ao restaurar conversas novas, suas pastas de trabalho serão ajustadas para esses destinos. Links antigos no texto e caminhos fora das pastas incluídas permanecem como estavam.', QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
        if reply != QMessageBox.StandardButton.Yes: return
        from vault_projects import restore_projects
        def restored(result):
            self.project_locations = result['mapping']; self.project_plan = None; self.projects_apply.setEnabled(False)
            self.add_history('Pastas restauradas', '%s arquivos novos' % result['restored_files'])
            self.projects_summary.setText(result['message']); QMessageBox.information(self, 'Pastas restauradas', result['message'])
        self.work(lambda progress: restore_projects(self.engine, self.current_backup, self.projects_target.text(), progress), restored, 'Restaurando pastas dos projetos…')

    def choose_target(self):
        path = QFileDialog.getExistingDirectory(self, 'Escolher a pasta .codex de destino', self.restore_target.text())
        if path: self.restore_target.setText(path); self.apply_button.setEnabled(False)

    def choose_source(self):
        path = QFileDialog.getExistingDirectory(self, 'Escolher pasta de dados do Codex', str(self.source))
        if path:
            self.source = Path(path); self.source_edit.setText(path); self.selected.clear(); self.save_settings(); self.refresh()

    def choose_backup_dir(self):
        path = QFileDialog.getExistingDirectory(self, 'Escolher onde guardar os backups', str(self.backup_dir))
        if path: self.backup_dir = Path(path); self.backup_edit.setText(path); self.save_settings(); self.fill_backups()

    def open_backup_folder(self):
        self.backup_dir.mkdir(parents=True, exist_ok=True); QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.backup_dir)))

    def fill_history(self):
        if not hasattr(self, 'history_table'): return
        entries = list(reversed(self.history_entries)); self.history_table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            self.history_table.setRowHeight(row, 54)
            for column, text in enumerate([date_text(entry['date']), entry['operation'], entry['detail'], entry['status']]): self.history_table.setItem(row, column, QTableWidgetItem(text))

    def closeEvent(self, event):
        if self.busy:
            QMessageBox.information(self, 'Operação em andamento', 'Aguarde a operação terminar antes de fechar o Codex Backup.')
            event.ignore()
        else:
            event.accept()


def main():
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    if not QFontDatabase.families():
        for filename in ('segoeui.ttf', 'seguisb.ttf', 'segoeuib.ttf'):
            QFontDatabase.addApplicationFont(str(Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts' / filename))
    app.setApplicationName('Codex Backup'); app.setOrganizationName('CodexBackup')
    app.setStyle('Fusion'); app.setStyleSheet(STYLE); app.setFont(QFont('Segoe UI', 10))
    source = None
    if '--source' in sys.argv:
        source = sys.argv[sys.argv.index('--source') + 1]
    window = VaultWindow(source); window.show()
    if '--workspace-repair' in sys.argv:
        repair_file = Path(sys.argv[sys.argv.index('--workspace-repair') + 1])
        window.auto_workspace_repair = True
        def open_repair_when_ready():
            if window.busy:
                QTimer.singleShot(300, open_repair_when_ready); return
            window.load_backup(repair_file)
        QTimer.singleShot(700, open_repair_when_ready)
    if '--render' in sys.argv:
        output = sys.argv[sys.argv.index('--render') + 1]
        if '--render-cloud' in sys.argv:
            index = int(sys.argv[sys.argv.index('--render-cloud') + 1])
            window.navigate(3)
            window.cloud_tabs.setCurrentIndex(index)
        def render_ready():
            view = window.current_cloud_view()
            if window.busy or (view and view.page().isLoading()):
                QTimer.singleShot(250, render_ready); return
            window.grab().save(output); app.quit()
        QTimer.singleShot(1200, render_ready)
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
