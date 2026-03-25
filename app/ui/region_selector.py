from __future__ import annotations

from typing import Optional

from PySide6 import QtCore, QtGui, QtWidgets


class RegionSelector(QtWidgets.QDialog):
    def __init__(self, pixmap: QtGui.QPixmap) -> None:
        super().__init__(
            None,
            QtCore.Qt.WindowType.FramelessWindowHint
            | QtCore.Qt.WindowType.Dialog
            | QtCore.Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setModal(True)
        self._pixmap = pixmap
        self._start: Optional[QtCore.QPoint] = None
        self._end: Optional[QtCore.QPoint] = None
        self._rect: Optional[QtCore.QRect] = None
        self.setCursor(QtCore.Qt.CursorShape.CrossCursor)
        self.setWindowState(QtCore.Qt.WindowState.WindowFullScreen)

    @staticmethod
    def select(pixmap: QtGui.QPixmap) -> Optional[QtCore.QRect]:
        selector = RegionSelector(pixmap)
        result = selector.exec()
        if result != QtWidgets.QDialog.DialogCode.Accepted:
            return None
        return selector._rect

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            self._start = event.position().toPoint()
            self._end = self._start
            self._rect = None
            self.update()

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        if self._start:
            self._end = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        if self._start and self._end:
            self._rect = QtCore.QRect(self._start, self._end).normalized()
            self.accept()

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        if event.key() == QtCore.Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.drawPixmap(0, 0, self._pixmap)
        if self._start and self._end:
            rect = QtCore.QRect(self._start, self._end).normalized()
            painter.setPen(QtGui.QPen(QtGui.QColor("#3182ce"), 2))
            painter.drawRect(rect)
