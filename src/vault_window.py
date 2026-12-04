import sys

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QMainWindow


if sys.platform == 'win32':
    from ctypes import POINTER, WinDLL, byref, c_short
    from ctypes.wintypes import BOOL, HWND, MSG, POINT

    screen_to_client = WinDLL('user32').ScreenToClient
    screen_to_client.argtypes = (HWND, POINTER(POINT))
    screen_to_client.restype = BOOL


class ChromeWindow(QMainWindow):
    def nativeEvent(self, event_type, message):
        if sys.platform == 'win32' and event_type == b'windows_generic_MSG':
            event = MSG.from_address(int(message))
            if event.message == 0x0084:  # WM_NCHITTEST
                point = POINT(c_short(event.lParam & 0xFFFF).value, c_short(event.lParam >> 16).value)
                if screen_to_client(event.hWnd, byref(point)):
                    ratio = self.devicePixelRatioF()
                    position = QPoint(int(point.x / ratio), int(point.y / ratio))
                    hit = self.window_hit_test(position)
                    if hit is not None:
                        return True, hit
        return super().nativeEvent(event_type, message)

    def window_hit_test(self, position):
        # Return native Windows resize targets at the edges and HTCAPTION on the draggable strip.
        if not self.isMaximized() and not self.isFullScreen():
            edge = 5
            left = position.x() < edge
            right = position.x() >= self.width() - edge
            top = position.y() < edge
            bottom = position.y() >= self.height() - edge
            if top:
                return 13 if left else 14 if right else 12  # HTTOPLEFT, HTTOPRIGHT, HTTOP
            if bottom:
                return 16 if left else 17 if right else 15  # HTBOTTOMLEFT, HTBOTTOMRIGHT, HTBOTTOM
            if left or right:
                return 10 if left else 11  # HTLEFT, HTRIGHT
        drag = getattr(self, 'title_drag', None)
        if drag and drag.rect().contains(drag.mapFrom(self, position)):
            return 2  # HTCAPTION
        return None
