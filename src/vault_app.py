from __future__ import annotations

import base64
import hashlib
import html
import json
import os
from pathlib import Path
import sys
import tempfile
from datetime import datetime
import traceback
import zipfile

import markdown2
from PySide6.QtCore import Qt, QEvent, QPoint, QPointF, QRectF, QSize, QUrl, QObject, Signal, QSignalBlocker, QRunnable, QThreadPool, QTimer, QStandardPaths
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPixmap, QPainter, QPainterPath, QPen, QImage, QImageReader, QDesktopServices, QKeySequence, QShortcut, QTextDocument
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication, QWidget, QFrame, QLabel, QPushButton, QToolButton, QButtonGroup,
    QVBoxLayout, QHBoxLayout, QGridLayout, QStackedWidget, QLineEdit, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QCheckBox, QFileDialog,
    QMessageBox, QDialog, QTextBrowser, QProgressBar, QComboBox, QScrollArea,
    QMenu, QMenuBar, QSizePolicy, QSplitter, QListWidget, QTabBar, QSpinBox,
)

from vault_core import Catalog, VaultEngine, VaultError, app_data, default_home, human_size, normalized_path, now, APP_VERSION
from vault_web import CloudView, browser_profile, save_web_download
from vault_window import ChromeWindow


CLOUD_TABS = (
    ('Google Drive', 'folder', 'https://drive.google.com/drive/my-drive'),
    ('GitHub', 'layers', 'https://github.com/'),
    ('pCloud', 'cloud-upload', 'https://my.pcloud.com/'),
    ('Internxt', 'lock', 'https://drive.internxt.com/'),
    ('Proton Drive', 'shield', 'https://drive.proton.me/'),
    ('iCloud Drive', 'cloud', 'https://www.icloud.com/iclouddrive/'),
    ('MEGA', 'mega', 'https://mega.nz/'),
    ('Icedrive', 'snowflake', 'https://icedrive.net/dashboard'),
)

# Reserve room for a 32 px menu button and the horizontal item padding.
TABLE_ACTION_COLUMN_WIDTH = 64
WORKSPACE_WIDTH = 1080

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
    'stop': '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    'plus': '<path d="M12 4v16M4 12h16"/>',
    'image': '<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8" cy="8" r="2"/><path d="m3 17 6-6 4 4 3-3 5 5"/>',
    'export': '<path d="M13 3h8v8m0-8L10 14M9 4H3v17h17v-6"/>',
    'expand': '<path d="M9 3H3v6m12-6h6v6M3 15v6h6m12-6v6h-6"/>',
    'contract': '<path d="M3 9h6V3m12 6h-6V3M9 21v-6H3m12 6v-6h6"/>',
    'sidebar': '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16"/>',
    'sidebar-compact': '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M7 4v16"/>',
    'window-min': '<path d="M5 12h14"/>',
    'window-max': '<rect x="5" y="5" width="14" height="14" rx="1"/>',
    'window-restore': '<path d="M9 6V4h11v11h-2"/><rect x="4" y="8" width="12" height="12" rx="1"/>',
    'window-close': '<path d="m6 6 12 12M18 6 6 18"/>',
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


def show_actions_menu(menu, anchor):
    size = menu.sizeHint()
    origin = anchor.mapToGlobal(QPoint())
    screen = QApplication.screenAt(anchor.mapToGlobal(anchor.rect().center())) or anchor.screen()
    bounds = screen.availableGeometry()
    gap = 4
    x = origin.x() + anchor.width() - size.width()
    y = origin.y() + anchor.height() + gap
    if y + size.height() > bounds.bottom() + 1:
        y = origin.y() - gap - size.height()
    x = max(bounds.left(), min(x, bounds.right() + 1 - size.width()))
    y = max(bounds.top(), min(y, bounds.bottom() + 1 - size.height()))
    menu.exec(QPoint(x, y))


def date_text(value):
    try:
        date = datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone() if isinstance(value, str) else datetime.fromtimestamp(value)
        return date.strftime('%d/%m/%Y, %H:%M')
    except (ValueError, TypeError, OSError):
        return '—'


STYLE = '''
QWidget {font-family: "Segoe UI";font-size: 13px;color:#24324a;}
QMainWindow, QDialog {background:#ffffff;}
QFrame#TitleBar {background:#f2f5fa;border-bottom:1px solid #dfe6f1;}
QToolButton#TitleTool {color:#435675;background:transparent;border:1px solid transparent;}
QToolButton#TitleTool:hover {background:#e4ecf8;}
QToolButton#TitleTool:focus {border-color:#688bc5;}
QMenuBar#TitleMenu {background:transparent;color:#35445e;spacing:3px;}
QMenuBar#TitleMenu::item {background:transparent;border-radius:6px;padding:5px 9px;}
QMenuBar#TitleMenu::item:selected {background:#e4ecf8;color:#234b85;}
QToolButton[windowControl="true"] {background:transparent;border:0;border-radius:0;}
QToolButton[windowControl="true"]:hover {background:#e4ecf8;}
QToolButton[windowControl="true"]:focus {border:1px solid #688bc5;}
QToolButton#CloseWindow:hover {background:#f4dcd8;}
QFrame#Sidebar {background:#f7f9fc;border-right:1px solid #e2e8f0;}
QFrame#SidebarDivider {background:#e1e7f0;}
QFrame#SidebarBackupCard {background:#ffffff;border:1px solid #dde6f2;border-radius:10px;}
QLabel#SidebarBackupIcon {background:#e9f0fb;border-radius:7px;}
QLabel#SidebarStorage {font-size:13px;font-weight:650;color:#283956;}
QLabel#SidebarDetails {font-size:12px;color:#506079;}
QLabel#SidebarVersion {font-size:11px;color:#5d6b82;padding-left:4px;}
QLabel#Muted {color:#59667b;font-size:12px;}
QLabel#PageTitle {font-size:33px;font-weight:650;color:#18243a;}
QLabel#ConversationSummary {font-size:14px;color:#4f5f76;}
QLabel#EmptyStateTitle {font-size:18px;font-weight:650;color:#25354d;}
QLabel#SectionHeading {font-size:16px;font-weight:650;color:#25354d;}
QLabel#Subtitle {font-size:14px;color:#526077;}
QFrame#Card {background:white;border:1px solid #dfe6ef;border-radius:13px;}
QPushButton#ConversationTitle {text-align:left;background:transparent;border:1px solid transparent;border-radius:4px;padding:0 0 0 1px;font-size:14px;font-weight:600;color:#202020;}
QPushButton#ConversationTitle:hover {text-decoration:underline;}
QPushButton#ConversationTitle:focus {border-color:#878787;}
QTableWidget[workspaceTable="true"] {border:0;border-top:1px solid #e3eaf3;border-radius:0;}
QTableWidget[workspaceTable="true"] QHeaderView::section {background:#f4f7fc;border-bottom:1px solid #e3eaf3;color:#4f5f76;font-weight:600;}
QTableWidget#RestoreTable QHeaderView::section {padding:8px 10px;}
QFrame#ConversationViews {background:#f1f5fb;border:1px solid #dde6f2;border-radius:9px;}
QFrame#ConversationViews QToolButton:checked {background:#0169cc;}
QToolButton#ConversationActions, QToolButton#ConversationActions:hover {background:transparent;border:1px solid transparent;}
QToolButton#ConversationActions:pressed {background:#e4ecf8;}
QToolButton#ConversationActions:focus {border:1px solid #6b86b1;}
QComboBox#ConversationFilter {min-width:108px;padding-right:29px;}
QComboBox#ConversationFilter::down-arrow {image:none;}
QPushButton {background:#ffffff;border:1px solid #d9e2ee;border-radius:9px;padding:10px 16px;font-weight:550;min-height:19px;}
QPushButton:hover {background:#f1f5fb;border-color:#b6c8e2;}
QPushButton:disabled {color:#a5a5a5;background:#f4f6fa;border-color:#e7ebf1;}
QPushButton[primary="true"] {background:#0169cc;color:#ffffff;border-color:#0169cc;}
QPushButton[primary="true"]:hover {background:#0058ad;border-color:#0058ad;}
QPushButton[primary="true"]:disabled {background:#edf1f7;color:#63728a;border-color:#edf1f7;}
QPushButton[primary="true"]:disabled:hover {background:#edf1f7;}
QPushButton#RestoreOptions {padding-right:28px;}
QPushButton#RestoreOptions::menu-indicator {subcontrol-position:right center;right:11px;}
QPushButton#Nav {text-align:left;border:1px solid transparent;background:transparent;padding:0 11px;min-height:38px;max-height:38px;
  border-radius:8px;color:#384962;font-size:14px;font-weight:500;}
QPushButton#Nav[compact="true"] {text-align:center;padding:0;}
QPushButton#Nav:hover {background:#edf2fa;}
QPushButton#Nav:checked {background:#e9f3ff;border-color:#cfe4fb;color:#0169cc;font-weight:650;}
QPushButton#Nav:focus {border-color:#6689be;}
QToolButton {background:transparent;border:none;border-radius:7px;padding:5px;}
QToolButton:hover {background:#eaf0f8;}
QToolButton:checked {background:#202020;}
QLineEdit {background:#ffffff;border:1px solid #d9e2ee;border-radius:9px;padding:10px 12px;selection-background-color:#dae7fc;}
QLineEdit:focus {border-color:#688bc5;}
QComboBox {border:1px solid #d9e2ee;border-radius:8px;background:white;padding:8px 12px;min-width:105px;}
QComboBox::drop-down {border:0;width:20px;}
QTableWidget {background:white;border:1px solid #e0e7ef;border-radius:12px;gridline-color:#edf0f6;selection-background-color:#edf3fd;outline:0;}
QTableWidget::item {border-bottom:1px solid #edf1f6;padding:8px 12px;}
QTableWidget::item:selected {color:#222;background:#edf3fd;}
QHeaderView::section {background:#f5f7fb;border:none;border-bottom:1px solid #e2e8f1;padding:13px 12px;text-align:left;color:#54627b;font-size:12px;font-weight:500;}
QScrollArea#ConversationGrid, QWidget#ConversationGridViewport, QWidget#ConversationGridContent {background:#ffffff;}
QProgressBar {background:#e8eef7;border:0;border-radius:3px;max-height:6px;min-height:6px;}
QProgressBar::chunk {background:#3969ac;border-radius:3px;}
QScrollBar:vertical {width:8px;background:transparent;}
QScrollBar::handle:vertical {background:#c6d2e4;border-radius:4px;min-height:35px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QTextBrowser {border:0;background:white;padding:10px;}
QMenu {background:white;border:1px solid #ddd;border-radius:8px;padding:6px;}
QMenu::item {padding:9px 24px 9px 13px;}
QMenu::item:selected {background:#edf3fc;border-radius:5px;}
QLabel#Pill {background:#eef3fb;border-radius:6px;padding:4px 8px;color:#4b607f;font-size:11px;}
QFrame#Drop {border:1px dashed #c9c9c3;border-radius:14px;background:#fbfbf9;}
QLabel#Good {color:#21845b;font-size:12px;}
QLabel#Bad {color:#ad692c;font-size:12px;}
QToolTip {background:white;color:#333;border:1px solid #ddd;padding:6px;}
QFrame#CloudBrowser {background:#f6f9fe;}
QFrame#CloudTabStrip {background:#eaf0fa;}
QTabBar#CloudTabs::tab {background:transparent;color:#445774;border:1px solid transparent;border-bottom:0;
  border-top-left-radius:9px;border-top-right-radius:9px;min-height:23px;padding:8px;font-size:14px;font-weight:600;}
QTabBar#CloudTabs::tab:hover {background:#f0f5fc;}
QTabBar#CloudTabs::tab:selected {background:#ffffff;color:#0169cc;border-color:#d8e4f5;}
QFrame#CloudToolbar {background:white;border-bottom:1px solid #e1e9f5;}
QLineEdit#CloudLocation {background:#f0f5fc;color:#324d74;border:1px solid #dae5f6;border-radius:15px;padding:7px 12px;}
QLineEdit#CloudLocation:focus {background:#ffffff;border-color:#668dc9;}
QLabel#CloudQuiet {color:#4b607f;font-size:12px;}
QFrame#CloudStatus {background:#f6f9fe;border-bottom:1px solid #e0e9f7;}
QLabel#CloudSurfaceCover {background:#f8fbff;color:#4b607f;font-size:14px;}
QPushButton#CloudRetry {padding:4px 10px;min-height:18px;}
QToolButton#CloudZoom {min-width:44px;padding:4px 12px 4px 6px;color:#39557b;}
QToolButton#CloudZoom::menu-indicator {subcontrol-position:right center;right:1px;}
QProgressBar#CloudProgress {border:0;background:#e5edf9;border-radius:0;min-height:2px;max-height:2px;}
QProgressBar#CloudProgress::chunk {background:#0169cc;border-radius:0;}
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


def draw_conversation_check(painter, rect, state, enabled, focused=False):
    size = 17
    box = QRectF(0, 0, size, size)
    box.moveCenter(QRectF(rect).center())
    x, y = box.left(), box.top()
    marked = state != Qt.CheckState.Unchecked
    if marked:
        fill = QColor('#0169cc' if enabled else '#8b9db7')
        border = fill
    else:
        fill = QColor('#ffffff' if enabled else '#f4f7fb')
        border = QColor('#8295b0' if enabled else '#d3deed')

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(fill)
    painter.setPen(border)
    painter.drawRoundedRect(box, 4, 4)
    if marked:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        pen = QPen(QColor('#ffffff'), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        if state == Qt.CheckState.PartiallyChecked:
            painter.drawLine(QPointF(x + 4.5, y + 8.5), QPointF(x + 12.5, y + 8.5))
        else:
            mark = QPainterPath(QPointF(x + 4.2, y + 8.7))
            mark.lineTo(x + 7.2, y + 11.7)
            mark.lineTo(x + 12.8, y + 5.4)
            painter.drawPath(mark)
    if focused:
        painter.setPen(QColor('#577ab1'))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(box.adjusted(-2, -2, 2, 2), 6, 6)
    painter.restore()


class ConversationCheckBox(QCheckBox):
    def __init__(self):
        super().__init__()
        self.setFixedSize(24, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        with QPainter(self) as painter:
            draw_conversation_check(painter, self.rect(), self.checkState(), self.isEnabled(), self.hasFocus())

    def hitButton(self, position):
        return self.rect().contains(position)


class CheckHeader(QHeaderView):
    toggled = Signal(bool)

    def __init__(self, parent):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.check_state = Qt.CheckState.Unchecked
        self.has_rows = False

    def paintSection(self, painter, rect, index):
        super().paintSection(painter, rect, index)
        if index == 0:
            draw_conversation_check(painter, rect, self.check_state, self.has_rows)

    def mousePressEvent(self, event):
        if self.logicalIndexAt(event.position().toPoint()) == 0:
            if self.has_rows:
                self.toggled.emit(self.check_state != Qt.CheckState.Checked)
        else:
            super().mousePressEvent(event)


PREVIEW_IMAGE_SIZE = QSize(590, 540)


def preview_image_size(size):
    if not size.isValid() or size.isEmpty():
        return QSize(240, 160)
    if size.width() > PREVIEW_IMAGE_SIZE.width() or size.height() > PREVIEW_IMAGE_SIZE.height():
        return size.scaled(PREVIEW_IMAGE_SIZE, Qt.AspectRatioMode.KeepAspectRatio).expandedTo(QSize(1, 1))
    return size


class ConversationTitle(QPushButton):
    def __init__(self, title, callback):
        super().__init__(title)
        self.full_title = title
        self.setObjectName('ConversationTitle')
        self.setToolTip(title)
        self.setAccessibleName('Abrir conversa ' + title)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.clicked.connect(callback)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.setText(self.fontMetrics().elidedText(self.full_title, Qt.TextElideMode.ElideRight, max(0, self.width() - 4)))


class ConversationFilter(QComboBox):
    def __init__(self):
        super().__init__()
        self.setObjectName('ConversationFilter')
        self.indicator = icon('arrow', '#5d7090', 12).pixmap(12, 12)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.translate(self.width() - 15, self.height() / 2)
        painter.rotate(90)
        painter.drawPixmap(-6, -6, self.indicator)
        painter.end()


class SafeBrowser(QTextBrowser):
    def loadResource(self, resource_type, name):
        if name.scheme() in ('http', 'https'):
            return None
        if resource_type == QTextDocument.ResourceType.ImageResource.value and name.isLocalFile():
            reader = QImageReader(name.toLocalFile())
            size = reader.size()
            if size.isValid():
                reader.setScaledSize(preview_image_size(size))
                return reader.read()
            return QImage()
        return super().loadResource(resource_type, name)


class Preview(QDialog):
    def __init__(self, catalog, chat, parent=None):
        super().__init__(parent)
        self.catalog = catalog; self.chat = chat; self.messages = catalog.messages(chat)
        self.page_size = 60
        self.page_count = max(1, (len(self.messages) + self.page_size - 1) // self.page_size)
        self.setWindowTitle(chat.title + ' — Codex Backup')
        self.resize(1050, 850); self.setMinimumSize(720, 500)
        layout = QVBoxLayout(self); layout.setContentsMargins(24, 20, 24, 16); layout.setSpacing(12)
        top = QHBoxLayout(); title = label(chat.title, size=18, bold=True); top.addWidget(title, 1)
        top.addWidget(button('Exportar HTML', 'export', callback=self.export))
        layout.addLayout(top)
        self.meta = label('', 'Muted'); layout.addWidget(self.meta)
        self.browser = SafeBrowser(); self.browser.setOpenLinks(False)
        self.browser.anchorClicked.connect(self.open_link); layout.addWidget(self.browser, 1)
        nav = QHBoxLayout(); self.older = button('Mensagens anteriores', 'left', callback=lambda: self.page.stepDown())
        self.newer = button('Mensagens seguintes', 'arrow', callback=lambda: self.page.stepUp())
        self.page = QSpinBox(); self.page.setRange(1, self.page_count); self.page.setValue(self.page_count)
        self.page.setAccessibleName('Página da conversa'); self.page.setSuffix(f' de {self.page_count}')
        self.page.setKeyboardTracking(False); self.page.valueChanged.connect(self.render)
        nav.addWidget(self.older); nav.addStretch(); nav.addWidget(label('Página')); nav.addWidget(self.page)
        self.counter = label('', 'Muted'); nav.addWidget(self.counter); nav.addStretch(); nav.addWidget(self.newer)
        layout.addLayout(nav)
        self.render()
        self.browser.verticalScrollBar().setValue(self.browser.verticalScrollBar().maximum())

    def image_path(self, value):
        if not isinstance(value, str) or not value:
            return None
        try:
            return self.resolve_image(value)
        except (OSError, ValueError):
            return None

    def resolve_image(self, value):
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

    def document_parts(self, messages, standalone=False):
        yield '<html><head><meta charset="utf-8"><style>body{font-family:Segoe UI,Arial;font-size:14px;color:#262626;margin:12px 14px}p{margin:6px 0}pre{background:#f2f2ef;white-space:pre-wrap}code{font-family:Consolas;font-size:12px}h4{margin:12px 0 5px}.when{color:#626262}blockquote{color:#555}a{color:#315d9a}</style></head><body>'
        for message in messages:
            who = 'Você' if message.role == 'user' else 'Codex' if message.role == 'assistant' else 'Imagem gerada'
            yield '<h4>' + who + ' <span class="when"> · ' + html.escape(date_text(message.timestamp)) + '</span></h4>'
            text = message.text
            if hasattr(self.catalog, '_preview_media'):
                from vault_core import rewrite_media
                text = rewrite_media(text, self.catalog._preview_media, 'text')
            yield str(markdown2.markdown(text, safe_mode='escape', extras=['fenced-code-blocks', 'tables', 'break-on-newline']))
            for value in message.images:
                path = self.image_path(value)
                reader = QImageReader(str(path)) if path else None
                if not reader or not reader.canRead():
                    yield '<p class="when">Imagem indisponível ou ilegível nesta cópia.</p>'
                    continue
                size = preview_image_size(reader.size())
                if standalone:
                    image_format = bytes(reader.format()).decode()
                    mime = {'svg': 'svg+xml', 'jpg': 'jpeg'}.get(image_format, image_format)
                    try:
                        source = f'data:image/{mime};base64,' + base64.b64encode(path.read_bytes()).decode()
                    except OSError:
                        yield '<p class="when">Imagem indisponível durante a exportação.</p>'
                        continue
                else:
                    source = QUrl.fromLocalFile(str(path)).toString()
                link = html.escape(source, quote=True)
                yield f'<p><img src="{link}" width="{size.width()}" height="{size.height()}"></p>'
                if not standalone:
                    yield f'<p><a href="{link}">Abrir imagem original</a></p>'
        yield '</body></html>'

    def render(self):
        start = (self.page.value() - 1) * self.page_size
        end = min(len(self.messages), start + self.page_size)
        self.browser.setHtml(''.join(self.document_parts(self.messages[start:end])) if self.messages else '<p>Esta conversa não contém mensagens para exibir.</p>')
        self.meta.setText('%s mensagens e imagens · até %s · leitura direta dos arquivos' % (len(self.messages), date_text(self.messages[-1].timestamp) if self.messages else '—'))
        self.counter.setText('%s–%s de %s' % (start + 1 if self.messages else 0, end, len(self.messages)))
        self.older.setEnabled(start > 0); self.newer.setEnabled(end < len(self.messages))
        self.browser.verticalScrollBar().setValue(0)

    def export(self):
        filename = ''.join(c for c in self.chat.title if c.isalnum() or c in ' -_')[:70]
        path, _ = QFileDialog.getSaveFileName(self, 'Exportar conversa com imagens', filename + '.html', 'Página HTML (*.html)')
        if path:
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=Path(path).parent, delete=False) as output:
                    temporary = Path(output.name)
                    output.writelines(self.document_parts(self.messages, standalone=True))
                temporary.replace(path)
            except OSError as exc:
                QMessageBox.warning(self, 'Falha ao exportar', str(exc)); return
            finally:
                if temporary:
                    temporary.unlink(missing_ok=True)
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


class VaultWindow(ChromeWindow):
    def __init__(self, source=None):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowMinMaxButtonsHint | Qt.WindowType.WindowCloseButtonHint)
        self.setWindowTitle('Codex Backup')
        self.setWindowIcon(QApplication.windowIcon())
        self.resize(1370, 910); self.setMinimumSize(1060, 720)
        self.settings_file = app_data() / 'settings.json'
        try:
            self.settings = json.loads(self.settings_file.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            self.settings = {}
        if not isinstance(self.settings, dict):
            self.settings = {}
        self.source = Path(source or self.settings.get('source') or default_home())
        self.backup_dir = Path(self.settings.get('backup_dir') or documents_folder() / 'Codex Backup')
        self.engine = VaultEngine(); self.catalog = None; self.selected = set(); self.visible_chats = []
        self.catalog_error = ''
        self.pool = QThreadPool(); self.pool.setMaxThreadCount(2); self.tasks = []; self.busy = False
        self.history_entries = self.settings.get('history', [])
        self.backups = []; self.current_backup = None; self.restore_manifest = None
        self.project_plan = None
        self.cloud_expanded = False
        self.sidebar_collapsed = False
        self.cloud_sidebar_collapsed = True
        self.page_history = []
        self.page_history_position = -1
        self.build_ui()
        QTimer.singleShot(100, self.refresh)

    def save_settings(self):
        self.settings.update(source=str(self.source), backup_dir=str(self.backup_dir), history=self.history_entries[-100:])
        self.settings_file.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2), encoding='utf-8')

    def add_history(self, operation, detail, status='Concluído'):
        self.history_entries.append({'date': now(), 'operation': operation, 'detail': detail, 'status': status})
        self.save_settings(); self.fill_history()

    def build_ui(self):
        central = QWidget(); self.setCentralWidget(central)
        frame = QVBoxLayout(central); frame.setContentsMargins(0, 0, 0, 0); frame.setSpacing(0)
        frame.addWidget(self.make_title_bar())
        workspace = QWidget()
        frame.addWidget(workspace, 1)
        shell = QHBoxLayout(workspace); shell.setContentsMargins(0, 0, 0, 0); shell.setSpacing(0)
        shell.addWidget(self.make_sidebar())
        self.body = QVBoxLayout(); shell.addLayout(self.body, 1)
        self.profile_bar, profile_content = self.centered_workspace()
        breadcrumb = QHBoxLayout(profile_content); breadcrumb.setContentsMargins(0, 0, 0, 0)
        breadcrumb.addStretch()
        self.source_chip = label('Perfil local', 'Pill'); breadcrumb.addWidget(self.source_chip)
        self.refresh_button = tool('refresh', 'Atualizar conversas · F5', self.refresh); breadcrumb.addWidget(self.refresh_button)
        self.body.addWidget(self.profile_bar)
        self.pages = QStackedWidget(); self.body.addWidget(self.pages, 1)
        self.dashboard = self.make_dashboard(); self.pages.addWidget(self.dashboard)
        self.backup_page = self.make_backups(); self.pages.addWidget(self.backup_page)
        self.cloud_page = self.make_cloud(); self.pages.addWidget(self.cloud_page)
        self.restore_page = self.make_restore(); self.pages.addWidget(self.restore_page)
        self.history_page = self.make_history(); self.pages.addWidget(self.history_page)
        self.settings_page = self.make_settings(); self.pages.addWidget(self.settings_page)
        self.activity_footer, self.activity_content = self.centered_workspace()
        self.activity_layout = QHBoxLayout(self.activity_content)
        self.activity = label('Preparando o catálogo…', 'Muted'); self.activity_layout.addWidget(self.activity, 1)
        self.activity_bar = QProgressBar(); self.activity_bar.setFixedWidth(120); self.activity_bar.setRange(0, 0); self.activity_bar.hide(); self.activity_layout.addWidget(self.activity_bar)
        self.body.addWidget(self.activity_footer)
        self.cloud_expand_shortcut = QShortcut(QKeySequence('F11'), self, activated=self.toggle_cloud_expanded)
        self.navigate(1)

    def make_title_bar(self):
        bar = QFrame()
        bar.setObjectName('TitleBar')
        bar.setFixedHeight(40)
        row = QHBoxLayout(bar)
        row.setContentsMargins(8, 0, 0, 1)
        row.setSpacing(3)
        self.sidebar_toggle = tool('sidebar', 'Recolher barra lateral', self.toggle_sidebar)
        self.title_back = tool('left', 'Voltar à seção anterior', lambda: self.move_section_history(-1))
        self.title_forward = tool('arrow', 'Avançar para a próxima seção', lambda: self.move_section_history(1))
        self.sidebar_icons = {False: self.sidebar_toggle.icon(), True: icon('sidebar-compact', size=19)}
        for control in (self.sidebar_toggle, self.title_back, self.title_forward):
            control.setObjectName('TitleTool')
            control.setAccessibleName(control.toolTip())
            row.addWidget(control)
        row.addSpacing(5)

        menus = QMenuBar(bar)
        menus.setObjectName('TitleMenu')
        menus.setNativeMenuBar(False)
        file_menu = menus.addMenu('&Arquivo')
        file_menu.addAction('Criar backup', QKeySequence('Ctrl+B'), self.backup_selected)
        file_menu.addAction('Abrir backup para restaurar…', QKeySequence('Ctrl+O'), self.choose_restore)
        file_menu.addAction('Abrir pasta de backups', self.open_backup_folder)
        file_menu.addSeparator()
        file_menu.addAction('Sair', self.close)
        edit_menu = menus.addMenu('&Editar')
        edit_menu.addAction('Buscar conversas', QKeySequence('Ctrl+F'), self.focus_conversation_search)
        view_menu = menus.addMenu('E&xibir')
        self.sidebar_action = view_menu.addAction('Recolher barra lateral', QKeySequence('Ctrl+Shift+L'), self.toggle_sidebar)
        view_menu.addAction('Atualizar conversas', QKeySequence('F5'), self.refresh)
        help_menu = menus.addMenu('A&juda')
        help_menu.addAction('Sobre o Codex Backup', self.show_about)
        row.addWidget(menus, 0, Qt.AlignmentFlag.AlignVCenter)
        self.title_drag = QWidget()
        row.addWidget(self.title_drag, 1)

        controls = QHBoxLayout()
        controls.setSpacing(0)
        minimize = self.window_control('window-min', 'Minimizar', self.showMinimized)
        self.maximize = self.window_control('window-max', 'Maximizar', self.toggle_maximized)
        self.maximize_icons = {False: self.maximize.icon(), True: icon('window-restore', '#384a64', 15)}
        close = self.window_control('window-close', 'Fechar', self.close)
        close.setObjectName('CloseWindow')
        for control in (minimize, self.maximize, close):
            controls.addWidget(control)
        row.addLayout(controls)
        return bar

    def window_control(self, symbol, text, callback):
        control = tool(symbol, text, callback)
        control.setProperty('windowControl', True)
        control.setIcon(icon(symbol, '#384a64', 15))
        control.setIconSize(QSize(15, 15))
        control.setFixedSize(46, 39)
        control.setAccessibleName(text)
        return control

    def toggle_maximized(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, 'maximize'):
            maximized = self.isMaximized()
            action = 'Restaurar tamanho da janela' if maximized else 'Maximizar'
            self.maximize.setIcon(self.maximize_icons[maximized])
            self.maximize.setToolTip(action)
            self.maximize.setAccessibleName(action)

    def show_about(self):
        QMessageBox.about(self, 'Sobre o Codex Backup', f'Codex Backup {APP_VERSION}\n\nBackups de conversas e projetos do Codex.')

    def make_sidebar(self):
        self.sidebar = QFrame()
        self.sidebar.setObjectName('Sidebar')
        self.side_layout = QVBoxLayout(self.sidebar)
        self.side_layout.setSpacing(4)

        self.nav = QButtonGroup(self.sidebar)
        self.nav.idClicked.connect(self.navigate)
        sections = (('Conversas', 'chat'), ('Backups', 'layers'), ('Nuvem', 'cloud'),
                    ('Restaurar', 'restore'), ('Histórico', 'history'), ('Configurações', 'settings'))
        for index, (title, symbol) in enumerate(sections, start=1):
            if index == 5:
                divider = QFrame()
                divider.setObjectName('SidebarDivider')
                divider.setFixedHeight(1)
                self.side_layout.addSpacing(6)
                self.side_layout.addWidget(divider)
                self.side_layout.addSpacing(6)
            item = button('  ' + title)
            item.setIcon(icon(symbol, '#455975', 18))
            item.setIconSize(QSize(18, 18))
            item.setObjectName('Nav')
            item.setCheckable(True)
            item.setAccessibleName(title)
            item.setToolTip(title)
            self.nav.addButton(item, index)
            self.side_layout.addWidget(item)

        self.side_layout.addStretch()
        self.sidebar_info = QWidget()
        info = QVBoxLayout(self.sidebar_info)
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(9)
        backup_card = QFrame()
        backup_card.setObjectName('SidebarBackupCard')
        card_row = QHBoxLayout(backup_card)
        card_row.setContentsMargins(10, 10, 10, 10)
        card_row.setSpacing(9)
        mark = label('', 'SidebarBackupIcon')
        mark.setFixedSize(29, 29)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setPixmap(icon('layers', '#48658f', 16).pixmap(16, 16))
        card_row.addWidget(mark)
        storage_text = QVBoxLayout()
        storage_text.setSpacing(3)
        storage_text.addWidget(label('Backups locais', 'SidebarStorage'))
        self.storage_label = label('Nenhum backup salvo', 'SidebarDetails')
        self.storage_label.setWordWrap(True)
        storage_text.addWidget(self.storage_label)
        card_row.addLayout(storage_text, 1)
        info.addWidget(backup_card)
        info.addWidget(label(f'Versão {APP_VERSION}', 'SidebarVersion'))
        self.side_layout.addWidget(self.sidebar_info)
        return self.sidebar

    def make_dashboard(self):
        page, layout = self.workspace_layout()
        heading = QHBoxLayout(); texts = QVBoxLayout(); texts.setSpacing(5)
        texts.addWidget(label('Conversas', 'PageTitle'))
        self.conversation_summary = label('Carregando conversas…', 'ConversationSummary')
        texts.addWidget(self.conversation_summary); heading.addLayout(texts, 1)
        self.backup_button = button('Criar backup de todas', primary=True, callback=self.backup_selected)
        self.backup_button.setEnabled(False)
        heading.addWidget(self.backup_button, 0, Qt.AlignmentFlag.AlignVCenter); layout.addLayout(heading)
        toolbar = QHBoxLayout(); toolbar.setSpacing(10)
        self.search = QLineEdit(); self.search.setPlaceholderText('Buscar conversas'); self.search.setAccessibleName('Buscar conversas')
        self.search.setClearButtonEnabled(True); self.search.addAction(icon('search', '#657895', 17), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setMinimumWidth(210); self.search.setMaximumWidth(390)
        self.search.textChanged.connect(self.fill_chats); toolbar.addWidget(self.search, 1)
        self.filter = ConversationFilter(); self.filter.setAccessibleName('Filtrar conversas por situação')
        self.filter.addItems(['Todas', 'Ativas', 'Arquivadas']); self.filter.currentTextChanged.connect(self.fill_chats); toolbar.addWidget(self.filter)
        toolbar.addStretch()
        self.list_toggle = tool('list', 'Exibir em lista', lambda: self.change_view(False)); self.list_toggle.setCheckable(True); self.list_toggle.setChecked(True); self.list_toggle.setIcon(icon('list', '#ffffff', 19))
        self.grid_toggle = tool('grid', 'Exibir em cartões', lambda: self.change_view(True)); self.grid_toggle.setCheckable(True)
        self.list_toggle.setAccessibleName('Visualização em lista'); self.grid_toggle.setAccessibleName('Visualização em cartões')
        views = QFrame(); views.setObjectName('ConversationViews'); view_controls = QHBoxLayout(views)
        view_controls.setContentsMargins(3, 3, 3, 3); view_controls.setSpacing(2)
        view_controls.addWidget(self.list_toggle); view_controls.addWidget(self.grid_toggle); toolbar.addWidget(views); layout.addLayout(toolbar)
        self.chat_stack = QStackedWidget(); layout.addWidget(self.chat_stack, 1)
        self.conversation_grid = False
        self.conversation_checks = {}
        self.table = QTableWidget(0, 6); self.table.setObjectName('ConversationTable'); self.table.setProperty('workspaceTable', True)
        header = CheckHeader(self.table); self.table.setHorizontalHeader(header); header.toggled.connect(self.select_all)
        self.table.setHorizontalHeaderLabels(['', 'Conversa', 'Mensagens', 'Atualizada em', 'Tamanho', ''])
        self.table.verticalHeader().hide(); self.table.setShowGrid(False); self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for col, width in [(0, 52), (2, 100), (3, 165), (4, 90), (5, TABLE_ACTION_COLUMN_WIDTH)]:
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed); self.table.setColumnWidth(col, width)
        self.table.cellDoubleClicked.connect(lambda row, column: self.preview_chat(self.visible_chats[row]) if row < len(self.visible_chats) else None)
        self.chat_stack.addWidget(self.table)
        self.grid_scroll = QScrollArea()
        self.grid_scroll.setObjectName('ConversationGrid')
        self.grid_scroll.viewport().setObjectName('ConversationGridViewport')
        self.grid_scroll.setWidgetResizable(True)
        self.grid_scroll.setFrameShape(QFrame.Shape.NoFrame)
        grid_content = QWidget()
        grid_content.setObjectName('ConversationGridContent')
        grid_content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        cards = QVBoxLayout(grid_content)
        cards.setContentsMargins(0, 0, 0, 0)
        self.grid_layout = QGridLayout()
        self.grid_layout.setSpacing(14)
        cards.addLayout(self.grid_layout)
        cards.addStretch()
        self.grid_scroll.setWidget(grid_content)
        self.chat_stack.addWidget(self.grid_scroll)
        empty = QWidget(); empty_layout = QVBoxLayout(empty); empty_layout.setSpacing(10); empty_layout.addStretch(1)
        self.empty_conversations_title = label('', 'EmptyStateTitle')
        empty_layout.addWidget(self.empty_conversations_title, 0, Qt.AlignmentFlag.AlignHCenter)
        self.empty_conversations_action = button('Limpar filtros', callback=self.resolve_empty_conversations)
        empty_layout.addWidget(self.empty_conversations_action, 0, Qt.AlignmentFlag.AlignHCenter)
        empty_layout.addStretch(2); self.chat_stack.addWidget(empty)
        return page

    def centered_workspace(self):
        page = QWidget()
        outer = QHBoxLayout(page); outer.setContentsMargins(0, 0, 0, 0)
        content = QWidget()
        content.setMaximumWidth(WORKSPACE_WIDTH)
        outer.addWidget(content, 1)
        return page, content

    def workspace_layout(self):
        page, content = self.centered_workspace()
        layout = QVBoxLayout(content); layout.setContentsMargins(0, 4, 0, 0); layout.setSpacing(18)
        return page, layout

    def page_layout(self, title, subtitle, action=None):
        page, layout = self.workspace_layout()
        heading = QHBoxLayout(); copy = QVBoxLayout(); copy.setSpacing(5)
        copy.addWidget(label(title, 'PageTitle'))
        if subtitle:
            text = label(subtitle, 'ConversationSummary'); text.setWordWrap(True); copy.addWidget(text)
        heading.addLayout(copy, 1)
        if action:
            heading.addWidget(action, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(heading)
        return page, layout

    def table_with_empty_state(self, table, title, description):
        stack = QStackedWidget(); stack.addWidget(table)
        empty = QWidget(); content = QVBoxLayout(empty); content.setSpacing(8)
        content.addStretch(1)
        content.addWidget(label(title, 'EmptyStateTitle'), 0, Qt.AlignmentFlag.AlignHCenter)
        text = label(description, 'Subtitle'); text.setWordWrap(True); text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content.addWidget(text)
        content.addStretch(2); stack.addWidget(empty)
        stack.setCurrentIndex(1)
        return stack

    def make_backups(self):
        new_backup = button('Criar backup', primary=True, callback=self.backup_selected)
        page, layout = self.page_layout('Backups', 'Confira suas cópias locais e abra arquivos .cvault.', new_backup)
        actions = QHBoxLayout(); actions.addWidget(button('Abrir pasta de backups', callback=self.open_backup_folder)); actions.addWidget(button('Abrir arquivo .cvault', callback=self.open_backup_file)); actions.addStretch(); layout.addLayout(actions)
        self.backup_table = QTableWidget(0, 5); self.backup_table.setHorizontalHeaderLabels(['Arquivo', 'Criado em', 'Conversas', 'Tamanho', '']); self.style_table(self.backup_table)
        header = self.backup_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        for column, width in [(1, 165), (2, 94), (3, 94), (4, TABLE_ACTION_COLUMN_WIDTH)]:
            self.backup_table.setColumnWidth(column, width)
        self.backup_table.cellDoubleClicked.connect(lambda row, _: self.load_backup(self.backups[row], preview=True) if row < len(self.backups) else None)
        self.backup_results = self.table_with_empty_state(self.backup_table, 'Nenhum backup nesta lista', 'Crie um backup ou abra um arquivo .cvault que você já tem.')
        layout.addWidget(self.backup_results, 1)
        return page

    def make_cloud(self):
        browser = QFrame()
        browser.setObjectName('CloudBrowser')
        browser.setAccessibleName('Navegador da Nuvem')
        layout = QVBoxLayout(browser)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        strip = QFrame()
        strip.setObjectName('CloudTabStrip')
        tab_row = QHBoxLayout(strip)
        tab_row.setContentsMargins(0, 6, 0, 0)
        self.cloud_tabs = QTabBar()
        self.cloud_tabs.setObjectName('CloudTabs')
        self.cloud_tabs.setAccessibleName('Abas da página Nuvem')
        self.cloud_tabs.setDocumentMode(True)
        self.cloud_tabs.setDrawBase(False)
        self.cloud_tabs.setExpanding(True)
        self.cloud_tabs.setMovable(False)
        self.cloud_tabs.setTabsClosable(False)
        self.cloud_tabs.setIconSize(QSize(18, 18))
        self.cloud_tabs.setElideMode(Qt.TextElideMode.ElideRight)
        self.cloud_tabs.setUsesScrollButtons(True)
        for name, symbol, _ in CLOUD_TABS:
            index = self.cloud_tabs.addTab(icon(symbol, '#446995', 18), name)
            self.cloud_tabs.setTabToolTip(index, name)
        tab_row.addWidget(self.cloud_tabs, 1)
        layout.addWidget(strip)

        toolbar = QFrame()
        toolbar.setObjectName('CloudToolbar')
        toolbar_row = QHBoxLayout(toolbar)
        toolbar_row.setContentsMargins(12, 5, 12, 5)
        self.cloud_back = tool('left', 'Voltar', lambda: self.current_cloud_view().back())
        self.cloud_back.setAccessibleName('Voltar')
        toolbar_row.addWidget(self.cloud_back)
        self.cloud_forward = tool('arrow', 'Avançar', lambda: self.current_cloud_view().forward())
        self.cloud_reload = tool('refresh', 'Recarregar página', self.reload_or_stop_cloud)
        self.cloud_reload_icons = {False: self.cloud_reload.icon(), True: icon('stop', size=19)}
        self.cloud_forward.setAccessibleName('Avançar'); self.cloud_reload.setAccessibleName('Atualizar página')
        toolbar_row.addWidget(self.cloud_forward)
        toolbar_row.addWidget(self.cloud_reload)
        self.cloud_location = QLineEdit()
        self.cloud_location.setObjectName('CloudLocation')
        self.cloud_location.setAccessibleName('Endereço da página')
        self.cloud_location.setReadOnly(True)
        toolbar_row.addWidget(self.cloud_location, 1)
        self.cloud_zoom = QToolButton(); self.cloud_zoom.setObjectName('CloudZoom')
        self.cloud_zoom.setAccessibleName('Zoom da página'); self.cloud_zoom.setToolTip('Zoom da página')
        self.cloud_zoom.setText('100%'); self.cloud_zoom.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        zoom_menu = QMenu(self.cloud_zoom)
        for percentage in (80, 90, 100, 110, 125, 150):
            zoom_menu.addAction(f'{percentage}%', lambda checked=False, value=percentage: self.set_cloud_zoom(value))
        self.cloud_zoom.setMenu(zoom_menu); toolbar_row.addWidget(self.cloud_zoom)
        self.cloud_external = tool('export', 'Abrir serviço no navegador padrão', self.open_cloud_externally)
        self.cloud_external.setAccessibleName('Abrir serviço no navegador padrão')
        toolbar_row.addWidget(self.cloud_external)
        self.cloud_expand = tool('expand', 'Expandir navegador (F11)', self.toggle_cloud_expanded)
        self.cloud_expand.setAccessibleName('Expandir navegador')
        self.cloud_expand_icons = {False: self.cloud_expand.icon(), True: icon('contract', size=19)}
        toolbar_row.addWidget(self.cloud_expand)
        layout.addWidget(toolbar)

        self.cloud_progress = QProgressBar(); self.cloud_progress.setObjectName('CloudProgress')
        self.cloud_progress.setRange(0, 100); self.cloud_progress.setTextVisible(False)
        self.cloud_progress.setAccessibleName('Progresso de carregamento')
        layout.addWidget(self.cloud_progress)
        self.cloud_status = QFrame(); self.cloud_status.setObjectName('CloudStatus')
        status_row = QHBoxLayout(self.cloud_status); status_row.setContentsMargins(14, 5, 14, 5)
        self.cloud_web_note = label('', 'CloudQuiet')
        self.cloud_web_note.setWordWrap(True)
        status_row.addWidget(self.cloud_web_note, 1)
        self.cloud_retry = button('Tentar novamente', callback=self.reload_or_stop_cloud)
        self.cloud_retry.setObjectName('CloudRetry'); status_row.addWidget(self.cloud_retry)
        self.cloud_status.hide(); layout.addWidget(self.cloud_status)
        self.cloud_sections = QStackedWidget()
        # Keep WebEngine's compositor in a child window so first use does not recreate the app window.
        self.cloud_sections.setAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors)
        self.cloud_sections.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.cloud_profile = None
        self.cloud_start_error = ''
        for _ in CLOUD_TABS:
            placeholder = QWidget()
            web_layout = QVBoxLayout(placeholder)
            web_layout.setContentsMargins(0, 0, 0, 0)
            self.cloud_sections.addWidget(placeholder)
        layout.addWidget(self.cloud_sections, 1)
        self.cloud_tabs.currentChanged.connect(self.show_cloud_section)
        self.cloud_download_note = label('', 'CloudQuiet')
        self.cloud_download_note.setMargin(8)
        self.cloud_download_note.setWordWrap(True)
        self.cloud_download_note.hide()
        layout.addWidget(self.cloud_download_note)
        self.cloud_download_timer = QTimer(self.cloud_download_note)
        self.cloud_download_timer.setSingleShot(True)
        self.cloud_download_timer.timeout.connect(self.cloud_download_note.hide)
        return browser

    def show_cloud_download(self, text, active):
        self.cloud_download_timer.stop()
        self.cloud_download_note.setText(text)
        self.cloud_download_note.show()
        if not active:
            self.cloud_download_timer.start(9000)

    def toggle_cloud_expanded(self):
        if self.pages.currentWidget() is self.cloud_page:
            self.cloud_expanded = not self.cloud_expanded
            action = 'Recolher navegador' if self.cloud_expanded else 'Expandir navegador'
            self.cloud_expand.setIcon(self.cloud_expand_icons[self.cloud_expanded])
            self.cloud_expand.setAccessibleName(action)
            self.cloud_expand.setToolTip(f'{action} (F11)')
            self.update_sidebar(cloud=True)

    def show_cloud_section(self, index):
        self.cloud_sections.setCurrentIndex(index)
        view = self.ensure_cloud_view(index)
        if view is not None:
            view.start_service()
        self.update_cloud_address()

    def ensure_cloud_view(self, index):
        page = self.cloud_sections.widget(index)
        self.cloud_start_error = ''
        view = page.findChild(CloudView)
        if view is None:
            try:
                view = self.make_cloud_view(page, QUrl(CLOUD_TABS[index][2]))
            except OSError:
                self.cloud_start_error = 'Não foi possível abrir o perfil local do navegador. Tente novamente ou abra o serviço no navegador padrão.'
            else:
                page.layout().addWidget(view)
        return view

    def make_cloud_view(self, parent, service_url):
        if self.cloud_profile is None:
            self.cloud_profile = browser_profile(app_data() / 'cloud-browser', self)
            self.cloud_profile.downloadRequested.connect(lambda request: save_web_download(request, self, self.show_cloud_download))
        view = CloudView(self.cloud_profile, service_url, parent)
        view.navigation_changed.connect(lambda: self.update_cloud_address() if view is self.current_cloud_view() else None)
        view.page().newWindowRequested.connect(lambda request: self.open_cloud_popup(view, request))
        return view

    def current_cloud_view(self):
        return self.cloud_sections.currentWidget().findChild(CloudView)

    def reload_or_stop_cloud(self):
        view = self.current_cloud_view()
        if view is None:
            self.show_cloud_section(self.cloud_tabs.currentIndex())
        else:
            if view.state in ('loading', 'slow'):
                view.stop_loading()
            else:
                view.refresh_page()

    def set_cloud_zoom(self, percentage):
        view = self.current_cloud_view()
        if view is not None:
            view.setZoomFactor(percentage / 100)
            self.cloud_zoom.setText(f'{percentage}%')

    def update_cloud_address(self):
        view = self.current_cloud_view()
        self.cloud_back.setEnabled(bool(view and view.history().canGoBack()))
        self.cloud_forward.setEnabled(bool(view and view.history().canGoForward()))
        self.cloud_reload.setEnabled(view is not None)
        self.cloud_external.setEnabled(view is not None or bool(self.cloud_start_error))
        self.cloud_zoom.setEnabled(view is not None)
        loading = bool(view and view.state in ('loading', 'slow'))
        recoverable = bool(self.cloud_start_error or (view and view.state in ('failed', 'crashed', 'stopped')))
        reload_label = 'Parar carregamento' if loading else 'Recarregar página'
        if self.cloud_reload.toolTip() != reload_label:
            self.cloud_reload.setToolTip(reload_label); self.cloud_reload.setAccessibleName(reload_label)
            self.cloud_reload.setIcon(self.cloud_reload_icons[loading])
        self.cloud_progress.setValue(min(view.progress, 98) if loading else 0)
        self.cloud_retry.setVisible(recoverable)
        address = ''
        message = self.cloud_start_error
        if view:
            url = view.display_url
            address = url.toDisplayString(
                QUrl.ComponentFormattingOption.PrettyDecoded
                | QUrl.UrlFormattingOption.RemoveUserInfo
                | QUrl.UrlFormattingOption.RemoveQuery
                | QUrl.UrlFormattingOption.RemoveFragment
            )
            self.cloud_zoom.setText(f'{round(view.zoomFactor() * 100)}%')
            message = {
                'slow': 'A página está demorando. Você pode mudar de aba enquanto ela carrega.',
                'failed': 'Não foi possível carregar a página. Confira a conexão e tente novamente.',
                'crashed': 'A página parou de responder. Reabra esta aba para continuar.',
                'stopped': 'Carregamento interrompido.',
            }.get(view.state, '')
            if not message and not loading and url.host() == 'accounts.google.com':
                message = 'Se o Google bloquear o login, abra o Drive no navegador padrão.'
        if self.cloud_location.text() != address:
            self.cloud_location.setText(address)
            self.cloud_location.setCursorPosition(0)
        self.cloud_web_note.setText(message)
        self.cloud_status.setVisible(bool(message))

    def open_cloud_externally(self):
        view = self.current_cloud_view()
        url = view.service_url if view else QUrl(CLOUD_TABS[self.cloud_tabs.currentIndex()][2])
        if not QDesktopServices.openUrl(url):
            self.cloud_web_note.setText('O Windows não conseguiu abrir o navegador padrão.')
            self.cloud_status.show()

    def open_cloud_popup(self, opener, request):
        url = request.requestedUrl()
        if request.isUserInitiated() and url.scheme() == 'https' and url.host():
            opener.load(url)

    def make_restore(self):
        self.choose_restore_button = button('Escolher backup', primary=True, callback=self.choose_restore)
        page, layout = self.page_layout('Restaurar', 'Confira as conversas e o destino antes de iniciar a restauração.', self.choose_restore_button)
        layout.setSpacing(14)
        source_card = QFrame()
        source_card.setObjectName('Card')
        source_row = QHBoxLayout(source_card)
        source_row.setContentsMargins(16, 12, 16, 12)
        source_row.setSpacing(14)
        source_text = QVBoxLayout()
        source_text.setSpacing(5)
        self.restore_filename = label('Nenhum backup selecionado', 'SectionHeading')
        self.restore_filename.setWordWrap(True)
        self.restore_summary = label('Selecione um arquivo .cvault para começar.', 'Subtitle')
        self.restore_summary.setWordWrap(True)
        source_text.addWidget(self.restore_filename)
        source_text.addWidget(self.restore_summary)
        source_row.addLayout(source_text, 1)
        layout.addWidget(source_card)

        self.restore_details = QWidget()
        details = QVBoxLayout(self.restore_details)
        details.setContentsMargins(0, 0, 0, 0)
        details.setSpacing(10)
        destinations = QFrame()
        destinations.setObjectName('Card')
        destination_box = QVBoxLayout(destinations)
        destination_box.setContentsMargins(16, 12, 16, 12)
        destination_box.setSpacing(8)
        destination_box.addWidget(label('Pastas de destino', 'SectionHeading'))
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
        self.restore_table.setObjectName('RestoreTable')
        self.restore_table.setHorizontalHeaderLabels(['Conversa', 'Mensagens', 'Situação'])
        self.style_table(self.restore_table)
        self.restore_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.restore_table.setColumnWidth(1, 108)
        self.restore_table.setColumnWidth(2, 210)
        details.addWidget(self.restore_table, 1)

        options = button('Opções avançadas')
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
        self.plan_button = button('Conferir destino', callback=self.prepare_restore)
        self.apply_button = button('Restaurar conversas', primary=True, callback=self.apply_restore)
        self.apply_button.setEnabled(False)
        actions.addWidget(self.plan_button)
        actions.addWidget(self.apply_button)
        details.addLayout(actions)
        details.addWidget(label('Feche o Codex antes de restaurar.', 'Muted'))
        self.restore_target.textChanged.connect(self.invalidate_restore_plan)
        self.projects_target.textChanged.connect(self.invalidate_projects)
        layout.addWidget(self.restore_details, 1)
        self.restore_empty_space = QWidget()
        layout.addWidget(self.restore_empty_space, 1)
        self.restore_details.hide()
        return page

    def make_history(self):
        page, layout = self.page_layout('Histórico', 'Acompanhe os backups, verificações e restaurações neste perfil.')
        self.history_table = QTableWidget(0, 4)
        self.history_table.setHorizontalHeaderLabels(['Data', 'Operação', 'Detalhes', 'Situação']); self.style_table(self.history_table)
        self.history_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for column, width in [(0, 165), (1, 145), (3, 155)]: self.history_table.setColumnWidth(column, width)
        self.history_results = self.table_with_empty_state(self.history_table, 'Nenhuma atividade registrada', 'Os backups, verificações e restaurações aparecem aqui conforme você usa o aplicativo.')
        layout.addWidget(self.history_results, 1); self.fill_history()
        return page

    def make_settings(self):
        page, layout = self.page_layout('Configurações', 'Gerencie as pastas usadas pelo Codex Backup.')
        card = QFrame(); card.setObjectName('Card'); form = QVBoxLayout(card); form.setContentsMargins(22, 20, 22, 22); form.setSpacing(12)
        form.addWidget(label('Pastas locais', 'SectionHeading'))
        for field, title, path, action in (
            ('source_edit', 'Pasta de dados do Codex', self.source, self.choose_source),
            ('backup_edit', 'Pasta dos backups', self.backup_dir, self.choose_backup_dir),
        ):
            editor = QLineEdit(str(path)); editor.setReadOnly(True); editor.setAccessibleName(title)
            setattr(self, field, editor)
            caption = label(title); caption.setBuddy(editor); form.addWidget(caption)
            row = QHBoxLayout(); row.addWidget(editor, 1)
            change = button('Alterar pasta', callback=action); change.setAccessibleName('Alterar ' + title.lower())
            setattr(self, field + '_button', change)
            row.addWidget(change); form.addLayout(row)
        layout.addWidget(card)
        about = QFrame(); about.setObjectName('Card'); row = QHBoxLayout(about); row.setContentsMargins(22, 18, 22, 18)
        copy = QVBoxLayout(); copy.addWidget(label('Diagnóstico', 'SectionHeading'))
        copy.addWidget(label(f'Codex Backup · Versão {APP_VERSION}', 'Muted')); row.addLayout(copy, 1)
        row.addWidget(button('Abrir relatórios locais', callback=lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(app_data())))))
        layout.addWidget(about); layout.addStretch()
        return page

    def style_table(self, table):
        table.setProperty('workspaceTable', True)
        table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        table.verticalHeader().hide(); table.setShowGrid(False); table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); table.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def focus_conversation_search(self):
        self.navigate(1)
        self.search.setFocus()
        self.search.selectAll()

    def navigate(self, index, *, record=True):
        if record and (self.page_history_position < 0 or self.page_history[self.page_history_position] != index):
            del self.page_history[self.page_history_position + 1:]
            self.page_history.append(index)
            self.page_history_position = len(self.page_history) - 1
        self.title_back.setEnabled(self.page_history_position > 0)
        self.title_forward.setEnabled(self.page_history_position < len(self.page_history) - 1)
        self.nav.button(index).setChecked(True)
        self.pages.setCurrentIndex(index - 1)
        self.update_workspace_layout(index == 3)
        if index == 2: self.fill_backups()
        if index == 3: self.show_cloud_section(self.cloud_tabs.currentIndex())
        if index == 5: self.fill_history()

    def move_section_history(self, offset):
        position = self.page_history_position + offset
        if 0 <= position < len(self.page_history):
            self.page_history_position = position
            self.navigate(self.page_history[position], record=False)

    def toggle_sidebar(self):
        cloud = self.pages.currentWidget() is self.cloud_page
        if cloud and self.cloud_expanded:
            self.toggle_cloud_expanded()
            return
        if cloud:
            self.cloud_sidebar_collapsed = not self.cloud_sidebar_collapsed
        else:
            self.sidebar_collapsed = not self.sidebar_collapsed
        self.update_sidebar(cloud)

    def update_sidebar(self, cloud):
        hidden = cloud and self.cloud_expanded
        compact = self.cloud_sidebar_collapsed if cloud else self.sidebar_collapsed
        self.sidebar.setVisible(not hidden)
        self.sidebar.setFixedWidth(72 if compact else 216)
        self.side_layout.setContentsMargins(*(10, 14, 10, 16) if compact else (12, 18, 12, 16))
        self.sidebar_info.setVisible(not compact)
        for item in self.nav.buttons():
            if bool(item.property('compact')) != compact:
                item.setProperty('compact', compact)
                item.setText('' if compact else '  ' + item.accessibleName())
                item.style().unpolish(item)
                item.style().polish(item)
        action = 'Expandir barra lateral' if compact else 'Recolher barra lateral'
        if hidden:
            action = 'Mostrar barra lateral'
        self.sidebar_toggle.setIcon(self.sidebar_icons[compact or hidden])
        self.sidebar_toggle.setToolTip(action)
        self.sidebar_toggle.setAccessibleName(action)
        self.sidebar_action.setText(action)

    def update_workspace_layout(self, cloud):
        self.update_sidebar(cloud)
        self.profile_bar.setVisible(not cloud)
        self.body.setContentsMargins(*(0, 0, 0, 0) if cloud else (28, 16, 28, 16))
        self.body.setSpacing(0 if cloud else 12)
        self.activity_content.setMaximumWidth(16777215 if cloud else WORKSPACE_WIDTH)
        self.activity_layout.setContentsMargins(*(12, 4, 12, 4) if cloud else (0, 0, 0, 0))
        self.cloud_expand_shortcut.setEnabled(cloud)
        self.update_activity_footer()

    def update_activity_footer(self):
        self.activity_footer.setVisible(self.busy or self.pages.currentWidget() is not self.cloud_page)

    def work(self, function, done, description, *, failed=None):
        if self.busy:
            return
        self.busy = True; self.activity.setText(description); self.activity_bar.show()
        self.update_activity_footer()
        self.update_operation_controls()
        task = Task(function); self.tasks.append(task)
        def settled():
            self.busy = False; self.activity_bar.hide(); self.update_operation_controls()
            self.update_activity_footer()
            self.tasks.remove(task)
        def finish(result):
            settled()
            self.activity.clear()
            done(result)
        def fail(message):
            settled()
            self.activity.setText('Operação interrompida · confira o aviso')
            if failed is not None:
                failed(message)
            else:
                QMessageBox.warning(self, 'Codex Backup', message)
        task.signals.done.connect(finish); task.signals.error.connect(fail); task.signals.progress.connect(self.activity.setText); self.pool.start(task)

    def update_operation_controls(self):
        for control in (self.refresh_button, self.source_edit_button, self.backup_edit_button,
                        self.choose_restore_button, self.restore_details):
            control.setEnabled(not self.busy)
        self.selection_changed()

    def refresh(self):
        self.read_catalog(self.source)

    def read_catalog(self, source):
        if self.busy:
            return
        changing = self.source != source
        self.update_conversation_view()
        def load(progress):
            if not source.is_dir(): raise VaultError('Não encontrei essa pasta do Codex. Escolha a pasta correta em Configurações.')
            catalog = Catalog(source); catalog.scan(progress); return catalog
        def loaded(catalog):
            self.catalog_error = ''
            if changing:
                self.source = source
                self.source_edit.setText(str(source))
                self.selected.clear()
                self.save_settings()
            self.catalog = catalog
            self.selected &= {chat.id for chat in catalog.chats}
            self.fill_chats(); self.fill_backups()
            self.source_chip.setText('Perfil local · ' + source.parent.name)
        def unavailable(message):
            if changing:
                QMessageBox.warning(self, 'Pasta de dados indisponível', message)
                return
            self.catalog = None
            self.selected.clear()
            self.catalog_error = message
            self.source_chip.setText('Perfil local indisponível')
            self.fill_chats()
        self.work(load, loaded, 'Lendo conversas e continuações…', failed=unavailable)

    def filtered(self):
        if not self.catalog: return []
        text = self.search.text().casefold().strip(); mode = self.filter.currentText()
        return [c for c in self.catalog.chats if (mode != 'Ativas' or not c.archived) and (mode != 'Arquivadas' or c.archived)
                and (not text or text in c.title.casefold() or text in c.last_message.casefold())]

    def fill_chats(self):
        if not hasattr(self, 'table'): return
        self.conversation_checks.clear()
        self.visible_chats = self.filtered(); self.table.setRowCount(len(self.visible_chats))
        for row, chat in enumerate(self.visible_chats):
            self.table.setRowHeight(row, 61)
            wrap = QWidget(); check_layout = QHBoxLayout(wrap); check_layout.setContentsMargins(0, 0, 0, 0)
            check = self.conversation_checkbox(chat)
            check_layout.addWidget(check, 0, Qt.AlignmentFlag.AlignCenter); self.table.setCellWidget(row, 0, wrap)
            name = QWidget(); name_layout = QVBoxLayout(name); name_layout.setContentsMargins(0, 4, 10, 4); name_layout.setSpacing(1)
            name_layout.addStretch()
            name_layout.addWidget(ConversationTitle(chat.title, lambda checked=False, c=chat: self.preview_chat(c)))
            details = ['Arquivada'] if chat.archived else []
            if chat.images:
                details.append('1 imagem' if chat.images == 1 else f'{chat.images} imagens')
            if chat.warning:
                details.append('Revisão necessária')
            if details:
                name_layout.addWidget(label(' · '.join(details), 'Muted'))
            name_layout.addStretch(); self.table.setCellWidget(row, 1, name)
            for col, text in [(2, str(chat.messages)), (3, date_text(chat.updated)), (4, human_size(chat.size))]:
                item = QTableWidgetItem(text); item.setForeground(QColor('#54647a')); self.table.setItem(row, col, item)
            actions = QWidget(); actions_layout = QHBoxLayout(actions); actions_layout.setContentsMargins(0, 0, 0, 0)
            more = self.conversation_menu_button(chat)
            actions_layout.addWidget(more, 0, Qt.AlignmentFlag.AlignCenter); self.table.setCellWidget(row, 5, actions)
        self.fill_grid(); self.update_conversation_view(); self.selection_changed()

    def conversation_checkbox(self, chat):
        check = ConversationCheckBox()
        check.setAccessibleName('Selecionar ' + chat.title)
        check.setChecked(chat.id in self.selected)
        check.toggled.connect(lambda selected: self.toggle_chat(chat, selected))
        self.conversation_checks.setdefault(chat.id, []).append(check)
        return check

    def conversation_menu_button(self, chat):
        more = tool('more', 'Ações da conversa'); more.setObjectName('ConversationActions')
        more.setAccessibleName('Ações de ' + chat.title)
        more.clicked.connect(lambda: self.chat_menu(chat, more))
        return more

    def fill_grid(self):
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        columns = max(2, min(3, len(self.visible_chats)))
        for column in range(3):
            self.grid_layout.setColumnStretch(column, int(column < columns))
        for index, chat in enumerate(self.visible_chats):
            card = QFrame(); card.setObjectName('Card'); layout = QVBoxLayout(card); layout.setContentsMargins(18, 18, 18, 18); layout.setSpacing(12)
            top = QHBoxLayout(); top.addWidget(self.conversation_checkbox(chat)); top.addStretch()
            top.addWidget(self.conversation_menu_button(chat)); layout.addLayout(top)
            layout.addWidget(ConversationTitle(chat.title, lambda checked=False, c=chat: self.preview_chat(c)))
            count = '1 mensagem' if chat.messages == 1 else f'{chat.messages} mensagens'
            layout.addWidget(label(f'{count} · {human_size(chat.size)}', 'Muted'))
            layout.addWidget(label(date_text(chat.updated), 'Muted'))
            self.grid_layout.addWidget(card, index // columns, index % columns)

    def change_view(self, grid):
        self.conversation_grid = grid
        self.update_conversation_view()
        self.list_toggle.setChecked(not grid); self.grid_toggle.setChecked(grid)
        self.list_toggle.setIcon(icon('list', '#ffffff' if not grid else '#333333', 19)); self.grid_toggle.setIcon(icon('grid', '#ffffff' if grid else '#333333', 19))

    def update_conversation_view(self):
        if self.catalog_error:
            self.empty_conversations_title.setText('Não foi possível ler as conversas')
            self.empty_conversations_action.setText('Abrir configurações')
            self.chat_stack.setCurrentIndex(2)
            return
        if self.catalog is None or self.visible_chats:
            self.chat_stack.setCurrentIndex(int(self.conversation_grid))
            return
        has_conversations = bool(self.catalog.chats)
        self.empty_conversations_title.setText('Nenhum resultado' if has_conversations else 'Nenhuma conversa neste perfil')
        self.empty_conversations_action.setText('Limpar filtros' if has_conversations else 'Abrir configurações')
        self.chat_stack.setCurrentIndex(2)

    def resolve_empty_conversations(self):
        if self.catalog and self.catalog.chats:
            with QSignalBlocker(self.search), QSignalBlocker(self.filter):
                self.search.clear(); self.filter.setCurrentIndex(0)
            self.fill_chats()
            self.search.setFocus()
        else:
            self.navigate(6)

    def toggle_chat(self, chat, state):
        if state: self.selected.add(chat.id)
        else: self.selected.discard(chat.id)
        for check in self.conversation_checks[chat.id]:
            with QSignalBlocker(check):
                check.setChecked(state)
        self.selection_changed()

    def select_all(self, selected):
        for chat in self.visible_chats:
            if selected: self.selected.add(chat.id)
            else: self.selected.discard(chat.id)
        self.fill_chats()

    def selection_changed(self):
        header = self.table.horizontalHeader()
        selected_visible = sum(chat.id in self.selected for chat in self.visible_chats)
        header.has_rows = bool(self.visible_chats)
        header.check_state = Qt.CheckState.Unchecked
        if selected_visible:
            header.check_state = Qt.CheckState.Checked if selected_visible == len(self.visible_chats) else Qt.CheckState.PartiallyChecked
        header.viewport().update()
        chats = [c for c in (self.catalog.chats if self.catalog else []) if c.id in self.selected]
        if chats:
            count = len(chats)
            summary = ('1 conversa selecionada' if count == 1 else f'{count} conversas selecionadas') + ' · ' + human_size(sum(c.size for c in chats))
        elif self.catalog:
            count = len(self.catalog.chats)
            conversations = '1 conversa' if count == 1 else f'{count} conversas'
            if len(self.visible_chats) != count:
                summary = f'{len(self.visible_chats)} de {conversations}'
            else:
                summary = f'{conversations} · {human_size(sum(c.size for c in self.catalog.chats))}' if count else 'Conversas locais do Codex'
        elif self.catalog_error:
            summary = self.catalog_error
        else:
            summary = 'Carregando conversas…'
        self.conversation_summary.setText(summary)
        self.backup_button.setText('Criar backup' if chats else 'Criar backup de todas')
        self.backup_button.setEnabled(bool(self.catalog and self.catalog.chats and not self.busy))

    def preview_chat(self, chat):
        if chat.warning:
            QMessageBox.warning(self, 'Conversa incompleta', chat.warning); return
        Preview(self.catalog, chat, self).exec()

    def chat_menu(self, chat, widget):
        menu = QMenu(self)
        menu.addAction('Criar backup desta conversa', lambda: self.backup_ids({chat.id}))
        menu.addAction('Exportar HTML com imagens', lambda: self.export_chat(chat))
        menu.addAction('Abrir pasta do arquivo', lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(chat.canonical.parent))))
        show_actions_menu(menu, widget)

    def backup_menu(self, path, anchor):
        menu = QMenu(self)
        menu.addAction('Ver conteúdo', lambda: self.load_backup(path, preview=True))
        menu.addAction('Verificar integridade', lambda: self.verify_backup(path))
        menu.addSeparator()
        menu.addAction('Preparar restauração', lambda: self.load_backup(path))
        show_actions_menu(menu, anchor)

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
        folder = self.backup_dir
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            folder = documents_folder()
            self.activity.setText('A pasta configurada está indisponível. Escolha outro local para salvar.')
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
        entries = {}
        for path in paths:
            try:
                if path.is_file():
                    entries[path] = path.stat()
            except OSError:
                continue
        self.backups = sorted(entries, key=lambda path: entries[path].st_mtime, reverse=True)
        self.backup_table.setRowCount(len(self.backups))
        self.backup_results.setCurrentIndex(0 if self.backups else 1)
        for row, path in enumerate(self.backups):
            self.backup_table.setRowHeight(row, 58)
            try:
                with zipfile.ZipFile(path) as archive: metadata = json.loads(archive.read('manifest.json'))
                count = len(metadata.get('chats', [])); created = metadata.get('created', '')
            except Exception: count = '—'; created = ''
            filename = ConversationTitle(path.name, lambda checked=False, p=path: self.load_backup(p, preview=True))
            filename.setAccessibleName('Ver conteúdo de ' + path.name); filename.setToolTip(str(path))
            name_cell = QWidget(); name_layout = QHBoxLayout(name_cell); name_layout.setContentsMargins(0, 0, 8, 0)
            name_layout.addWidget(filename); self.backup_table.setCellWidget(row, 0, name_cell)
            for column, value in enumerate([date_text(created), str(count), human_size(entries[path].st_size)], start=1):
                self.backup_table.setItem(row, column, QTableWidgetItem(value))
            actions = QWidget(); layout = QHBoxLayout(actions); layout.setContentsMargins(0, 0, 0, 0)
            more = tool('more', 'Ações do backup'); more.setObjectName('ConversationActions')
            more.setAccessibleName('Ações de ' + path.name)
            more.clicked.connect(lambda checked=False, p=path, anchor=more: self.backup_menu(p, anchor))
            layout.addWidget(more, 0, Qt.AlignmentFlag.AlignCenter); self.backup_table.setCellWidget(row, 4, actions)
        stored = sum(entry.st_size for entry in entries.values())
        count = len(self.backups)
        copies = '1 backup' if count == 1 else f'{count} backups'
        self.storage_label.setText(f'{copies} · {human_size(stored)}' if count else 'Nenhum backup salvo')

    def verify_backup(self, path):
        def done(manifest):
            self.add_history('Verificação', path.name)
            QMessageBox.information(self, 'Backup íntegro', '%s arquivos conferidos por SHA-256.\n%s conversas no pacote.' % (len(manifest['files']), len(manifest['chats'])))
        self.work(lambda progress: self.engine.verify_backup(path, progress), done, 'Conferindo integridade…')

    def open_backup_file(self):
        if self.busy:
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Abrir backup', str(self.backup_dir), 'Backup Codex Backup (*.cvault)')
        if path:
            self.show_backup_contents(Path(path), remember=True)

    def choose_restore(self):
        if self.busy:
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Escolher backup para restaurar', str(self.backup_dir), 'Backup Codex Backup (*.cvault)')
        if path: self.load_backup(Path(path))

    def load_backup(self, path, preview=False):
        if self.busy:
            return
        if preview:
            self.show_backup_contents(path)
            return
        self.navigate(4)
        self.current_backup = None
        self.restore_manifest = None
        self.restore_details.hide()
        self.restore_empty_space.show()
        self.restore_filename.setText(path.name)
        self.restore_summary.setText('Conferindo o backup…')
        self.invalidate_projects()
        def loaded(manifest):
            self.current_backup = path; self.restore_manifest = manifest; self.restore_filename.setText(path.name)
            projects = manifest.get('projects', [])
            self.restore_empty_space.hide()
            self.restore_details.show()
            self.projects_row.setVisible(bool(projects))
            self.projects_summary.setVisible(bool(projects))
            self.apply_button.setText('Restaurar conversas e projetos' if projects else 'Restaurar conversas')
            self.projects_check.setEnabled(bool(projects))
            self.projects_check.setVisible(bool(projects))
            self.projects_apply.setVisible(bool(projects))
            self.cwd_button.setEnabled(bool(projects))
            self.cwd_button.setVisible(bool(projects))
            self.links_button.setEnabled(bool(manifest['chats']))
            self.restore_table.setRowCount(len(manifest['chats']))
            for row, chat in enumerate(manifest['chats']):
                self.restore_table.setRowHeight(row, 44)
                for column, value in enumerate([chat['title'], str(chat['messages']), 'A conferir']): self.restore_table.setItem(row, column, QTableWidgetItem(value))
            self.invalidate_projects()
            if getattr(self, 'auto_workspace_repair', False):
                self.auto_workspace_repair = False; QTimer.singleShot(200, self.prepare_workspace_repair)
        def unreadable(message):
            self.auto_workspace_repair = False
            self.restore_summary.setText(f'Não foi possível abrir o backup. {message}')
        self.work(lambda progress: self.engine.verify_backup(path, progress), loaded, 'Abrindo e conferindo o backup…', failed=unreadable)

    def preview_backup(self):
        if self.current_backup:
            self.show_backup_contents(self.current_backup)

    def show_backup_contents(self, path, *, remember=False):
        origin = self.pages.currentWidget()
        def loaded(result):
            catalog, manifest = result
            if remember:
                known = self.settings.setdefault('external_backups', [])
                if all(normalized_path(path) != normalized_path(entry) for entry in known):
                    known.append(str(path))
                    self.save_settings()
                self.fill_backups()
            if self.pages.currentWidget() is not origin:
                self.activity.setText('Prévia do backup pronta. Abra o arquivo na lista de backups.')
                return
            dialog = QDialog(self); dialog.setWindowTitle('Conversas deste backup'); dialog.resize(640, 370); layout = QVBoxLayout(dialog); layout.addWidget(label('Escolha uma conversa para conferir', size=16, bold=True))
            scroll = QScrollArea(); scroll.setWidgetResizable(True)
            listing = QWidget(); entries = QVBoxLayout(listing); scroll.setWidget(listing); layout.addWidget(scroll, 1)
            for chat in catalog.chats:
                control = button(chat.title + ' · %s mensagens' % chat.messages, 'chat', callback=lambda checked=False, c=chat: Preview(catalog, c, dialog).exec())
                control.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
                control.setToolTip(chat.title); entries.addWidget(control)
            entries.addStretch(); layout.addWidget(button('Fechar', callback=dialog.accept)); dialog.exec()
        self.work(lambda progress: self.engine.extract_preview(path, progress), loaded, 'Preparando a prévia com imagens…')

    def invalidate_restore_plan(self):
        self.apply_button.setEnabled(False)
        self.restore_summary.setToolTip('')
        if self.restore_manifest is None:
            return
        conversations = len(self.restore_manifest['chats'])
        files = len(self.restore_manifest['files'])
        conversation_text = '1 conversa' if conversations == 1 else f'{conversations} conversas'
        file_text = '1 arquivo verificado' if files == 1 else f'{files} arquivos verificados'
        self.restore_summary.setText(f'{conversation_text} · {file_text}. Confira o destino para continuar.')
        for row in range(self.restore_table.rowCount()):
            self.restore_table.item(row, 2).setText('A conferir')

    def prepare_restore(self):
        if self.busy:
            return
        if not self.current_backup:
            self.choose_restore(); return
        backup, target = self.current_backup, self.restore_target.text()
        project_target = self.projects_target.text()
        self.invalidate_restore_plan()
        if not target.strip() or (self.restore_manifest.get('projects') and not project_target.strip()):
            self.restore_summary.setText('Informe as pastas de destino antes de continuar.')
            return
        def plan_restore(progress):
            from vault_projects import inspect_project_destination
            plan = self.engine.restore_plan(backup, target, progress)
            projects = None
            if plan['manifest'].get('projects'):
                projects = inspect_project_destination(plan['manifest'], project_target, protected_profile=plan['target'])
            return plan, projects
        def invalid_destination(message):
            self.restore_summary.setText(f'Destino indisponível. {message}')
        def prepared(result):
            plan, projects = result
            if (backup, target, project_target) != (self.current_backup, self.restore_target.text(), self.projects_target.text()):
                return
            ids = {chat['id'] for chat in plan['incoming']}
            for row, chat in enumerate(plan['manifest']['chats']):
                self.restore_table.setItem(row, 2, QTableWidgetItem('Nova · será restaurada' if chat['id'] in ids else 'Já existe · será mantida'))
            new = len(plan['incoming'])
            existing = len(plan['skipped'])
            new_text = '1 conversa nova' if new == 1 else f'{new} conversas novas'
            existing_text = '1 já existente' if existing == 1 else f'{existing} já existentes'
            summary = f'{new_text} · {existing_text}.'
            has_projects_to_restore = False
            if projects:
                if projects['conflicts']:
                    first = projects['conflicts'][0]
                    conflicts = len(projects['conflicts'])
                    conflict_text = '1 conflito de projeto' if conflicts == 1 else f'{conflicts} conflitos de projeto'
                    self.restore_summary.setText(f'{summary} {conflict_text}. Escolha outro destino.')
                    self.restore_summary.setToolTip(first)
                    return
                project_files = len(projects['files'])
                new_files = '1 arquivo novo' if project_files == 1 else f'{project_files} arquivos novos'
                summary += f" Projetos: {new_files} · {projects['identical']} idênticos."
                has_projects_to_restore = projects['has_changes']
            self.restore_summary.setText(summary)
            self.apply_button.setEnabled(bool(plan['incoming'] or has_projects_to_restore))
        self.work(plan_restore, prepared, 'Conferindo o destino e as continuações…', failed=invalid_destination)

    def apply_restore(self):
        if self.busy or not self.current_backup or not self.restore_manifest or not self.apply_button.isEnabled():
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
        self.apply_button.setEnabled(False)
        def restored(result):
            self.add_history('Restauração', '%s conversas adicionadas' % result['restored'], 'Conferir no Codex')
            message = result['message']
            if result.get('projects'):
                project_message = result['projects']['message']
                self.projects_summary.setText(project_message)
                message = project_message + '\n\n' + message
            for row in range(self.restore_table.rowCount()):
                self.restore_table.item(row, 2).setText('Disponível no destino')
            self.restore_summary.setText(message)
            QMessageBox.information(self, 'Dados restaurados', message + ('\n\nCópia de recuperação: ' + result['recovery'] if result.get('recovery') else ''))
            if normalized_path(Path(target).resolve()) == normalized_path(self.source.resolve()):
                self.refresh()
        def restore_failed(message):
            self.invalidate_restore_plan()
            self.restore_summary.setText(f'A restauração não foi concluída. {message}')
        self.work(lambda progress: self.engine.restore(backup, target, progress, project_base=project_base, include_projects=bool(projects)),
                  restored, 'Preparando restauração protegida…', failed=restore_failed)

    def invalidate_projects(self):
        self.project_plan = None; self.projects_apply.setEnabled(False)
        if self.restore_manifest:
            projects = [project['name'] for project in self.restore_manifest.get('projects', [])]
            self.projects_summary.setToolTip(', '.join(projects))
            if len(projects) <= 2:
                self.projects_summary.setText('Pastas incluídas: ' + ', '.join(projects) if projects else '')
            else:
                self.projects_summary.setText(f'{len(projects)} pastas incluídas no backup')
        self.invalidate_restore_plan()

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
            self.add_history('Correção de links', result['message'])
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
        if self.busy or not self.current_backup: return
        from vault_projects import project_plan
        backup, destination = self.current_backup, self.projects_target.text()
        self.invalidate_projects()
        if not destination.strip():
            self.projects_summary.setText('Informe a pasta que vai receber os projetos.')
            return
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
        self.work(lambda progress: project_plan(self.engine, backup, destination, progress), prepared, 'Conferindo pastas e arquivos existentes…')

    def apply_projects(self):
        if not self.project_plan or self.project_plan['conflicts']: return
        locations = '\n'.join(p['target'] for p in self.project_plan['projects'])
        reply = QMessageBox.question(self, 'Restaurar pastas dos projetos?', 'Destinos:\n' + locations + '\n\nFeche o Codex. Os arquivos novos serão adicionados; arquivos diferentes bloqueiam a operação.\n\nDepois, ao restaurar conversas novas, suas pastas de trabalho serão ajustadas para esses destinos. Links antigos no texto e caminhos fora das pastas incluídas permanecem como estavam.', QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
        if reply != QMessageBox.StandardButton.Yes: return
        from vault_projects import restore_projects
        backup, destination = self.current_backup, self.projects_target.text()
        self.invalidate_restore_plan()
        def restored(result):
            self.project_plan = None; self.projects_apply.setEnabled(False)
            self.add_history('Pastas restauradas', '%s arquivos novos' % result['restored_files'])
            self.projects_summary.setText(result['message']); QMessageBox.information(self, 'Pastas restauradas', result['message'])
        self.work(lambda progress: restore_projects(self.engine, backup, destination, progress), restored, 'Restaurando pastas dos projetos…')

    def choose_target(self):
        path = QFileDialog.getExistingDirectory(self, 'Escolher a pasta .codex de destino', self.restore_target.text())
        if path: self.restore_target.setText(path); self.apply_button.setEnabled(False)

    def choose_source(self):
        if self.busy:
            return
        path = QFileDialog.getExistingDirectory(self, 'Escolher pasta de dados do Codex', str(self.source))
        if path:
            self.read_catalog(Path(path))

    def choose_backup_dir(self):
        if self.busy:
            return
        path = QFileDialog.getExistingDirectory(self, 'Escolher onde guardar os backups', str(self.backup_dir))
        if path: self.backup_dir = Path(path); self.backup_edit.setText(path); self.save_settings(); self.fill_backups()

    def open_backup_folder(self):
        try:
            self.backup_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            QMessageBox.warning(self, 'Pasta indisponível', 'Reconecte o dispositivo ou escolha outra pasta de backups em Configurações.')
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.backup_dir)))

    def fill_history(self):
        if not hasattr(self, 'history_table'): return
        entries = list(reversed(self.history_entries)); self.history_table.setRowCount(len(entries))
        self.history_results.setCurrentIndex(0 if entries else 1)
        for row, entry in enumerate(entries):
            self.history_table.setRowHeight(row, 54)
            for column, text in enumerate([date_text(entry['date']), entry['operation'], entry['detail'], entry['status']]):
                item = QTableWidgetItem(text); item.setToolTip(text); self.history_table.setItem(row, column, item)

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
    asset_root = Path(sys._MEIPASS) if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[1]
    app.setWindowIcon(QIcon(str(asset_root / 'assets' / 'vault.ico')))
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
