"""Đọc ảnh và video cho khung hình. Video đã được chuẩn bị thành dãy ảnh JPEG theo đúng số khung/giây
(bản xem trước), nên khung hình ở thời điểm t luôn là một tệp cố định: dựng song song ra y hệt."""
from __future__ import annotations

import os

import cv2
import numpy as np

from . import draw as D
from .kit import LRU


class Sources:
    def __init__(self):
        self.raw = LRU(10)
        self.base = LRU(24)
        self.vid = LRU(6)

    def image(self, path):
        def make():
            try:
                return D.load_rgb(path)
            except Exception:  # noqa: BLE001
                return np.full((540, 960, 3), 60, np.uint8)
        return self.raw.get_or(path, make)

    def fitted(self, path, w, h, focus=(0.5, 0.42), zoom=1.1):
        """Ảnh đã cắt đầy khung, lớn hơn khung zoom lần để có chỗ chuyển động."""
        key = (path, w, h, tuple(focus or (0.5, 0.42)), zoom)

        def make():
            a = self.image(path)
            H0, W0 = a.shape[:2]
            W1, H1 = int(round(w * zoom)), int(round(h * zoom))
            ar_img, ar_box = W0 / H0, w / h
            if ar_box > 1.15 and ar_img < 0.9 or ar_box < 0.87 and ar_img > 1.25:
                return D.contain_blur(a, W1, H1)       # ảnh dọc trong khung ngang: nền mờ của chính ảnh
            return D.cover_crop(a, W1, H1, focus or (0.5, 0.42))
        return self.base.get_or(key, make)

    def video_frame(self, shot, lt, w, h):
        """Khung của video ở giây lt tính từ lúc cảnh quay bắt đầu hiện."""
        d = shot.get("proxy")
        n = int(shot.get("frames") or 0)
        fps = float(shot.get("proxy_fps") or 25)
        if not d or not os.path.isdir(d) or n <= 0:
            if shot.get("poster") and os.path.exists(shot["poster"]):
                return D.cover_crop(self.image(shot["poster"]), w, h, shot.get("focus") or (0.5, 0.5))
            return np.full((h, w, 3), 40, np.uint8)
        i = min(n - 1, max(0, int(lt * fps)))
        key = (d, i, w, h)

        def make():
            a = cv2.imread(os.path.join(d, f"{i + 1:05d}.jpg"), cv2.IMREAD_COLOR)
            if a is None:
                return np.full((h, w, 3), 40, np.uint8)
            return D.cover_crop(cv2.cvtColor(a, cv2.COLOR_BGR2RGB), w, h, shot.get("focus") or (0.5, 0.5))
        return self.vid.get_or(key, make)

    def shot_frame(self, shot, t, a, b, w, h, move_amount=0.075):
        """Ảnh của một cảnh quay tại t, cảnh quay hiện từ a tới b."""
        if shot.get("type") == "video":
            return self.video_frame(shot, max(0.0, t - a), w, h)
        path = shot.get("path")
        if not path or not os.path.exists(path):
            return np.full((h, w, 3), 50, np.uint8)
        base = self.fitted(path, w, h, shot.get("focus"), 1.0 + move_amount * 1.6)
        u = D.cl((t - a + 0.6) / max(0.5, b - a + 1.2))
        return D.ken_burns(base, w, h, u, shot.get("move") or "vao", move_amount)
