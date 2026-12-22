"""Màn hình chờ lúc mở tool: con dấu DVT MAKER đóng xuống bìa hồ sơ, vạch đèn bàn quét ngang."""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QApplication, QWidget


class Splash(QWidget):
    W, H = 560, 320

    def __init__(self):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(self.W, self.H)
        self.t0 = time.time()
        self.msg = "Đang mở hồ sơ…"
        scr = QApplication.primaryScreen()
        if scr:
            g = scr.availableGeometry()
            self.move(g.center().x() - self.W // 2, g.center().y() - self.H // 2)

    def set_message(self, m: str) -> None:
        self.msg = m
        self.pump(0.0)

    def pump(self, sec: float) -> None:
        """Chạy hoạt ảnh trong sec giây (vòng sự kiện chưa chạy lúc này)."""
        end = time.time() + sec
        while True:
            self.update()
            QApplication.processEvents()
            if time.time() >= end:
                break
            time.sleep(0.016)

    def paintEvent(self, _e):
        t = time.time() - self.t0
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.W, self.H)
        p.setPen(Qt.NoPen)
        g = QRadialGradient(QPointF(self.W * 0.3, self.H * 0.25), self.W * 0.9)
        g.setColorAt(0, QColor("#2a2317"))
        g.setColorAt(0.55, QColor("#141518"))
        g.setColorAt(1, QColor("#0c0d0f"))
        p.setBrush(g)
        p.drawRoundedRect(r, 16, 16)
        # bìa hồ sơ
        p.save()
        p.translate(self.W * 0.5, self.H * 0.47)
        p.rotate(-3)
        p.setBrush(QColor("#c9a76a"))
        p.drawRoundedRect(QRectF(-170, -95, 340, 190), 6, 6)
        p.setBrush(QColor("#b8945a"))
        p.drawRoundedRect(QRectF(-170, -112, 120, 30), 5, 5)
        p.setPen(QPen(QColor(60, 40, 20, 140), 1.2))
        for k in range(4):
            p.drawLine(QPointF(-140, -40 + k * 22), QPointF(60 + (k % 2) * 40, -40 + k * 22))
        # con dấu đóng xuống
        u = min(1.0, max(0.0, (t - 0.15) / 0.35))
        if u > 0:
            s = 1.8 - 0.8 * (1 - (1 - u) ** 3)
            shake = 3 * math.sin(t * 60) * max(0.0, 1 - (t - 0.5) / 0.25) if t > 0.5 else 0
            p.translate(30 + shake, 20)
            p.rotate(-12)
            p.scale(s, s)
            a = int(230 * min(1.0, u * 1.4))
            p.setPen(QPen(QColor(215, 38, 61, a), 4))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(-110, -34, 220, 68), 6, 6)
            f = QFont("Inter", 22)
            f.setWeight(QFont.Black)
            f.setLetterSpacing(QFont.AbsoluteSpacing, 3)
            p.setFont(f)
            p.drawText(QRectF(-110, -34, 220, 68), Qt.AlignCenter, "DVT MAKER")
        p.restore()
        # vạch đèn quét
        x = (t * 260) % (self.W + 200) - 100
        lg = QLinearGradient(x - 80, 0, x + 80, 0)
        lg.setColorAt(0, QColor(242, 184, 75, 0))
        lg.setColorAt(0.5, QColor(242, 184, 75, 38))
        lg.setColorAt(1, QColor(242, 184, 75, 0))
        p.setBrush(lg)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(r, 16, 16)
        # chữ
        p.setPen(QColor("#f2b84b"))
        f = QFont("Inter", 10)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 3)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.drawText(QRectF(0, self.H - 62, self.W, 20), Qt.AlignCenter, "ĐIỀU TRA VÀ PHÂN TÍCH")
        p.setPen(QColor("#9b9a95"))
        p.setFont(QFont("Inter", 9))
        dots = "." * (1 + int(t * 3) % 3)
        p.drawText(QRectF(0, self.H - 38, self.W, 20), Qt.AlignCenter, self.msg.rstrip("….") + dots)
        p.end()

    def finish(self, w: QWidget) -> None:
        from PySide6.QtCore import QPropertyAnimation
        self.raise_()
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(260)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.finished.connect(self.close)
        anim.start()
        self._anim = anim
