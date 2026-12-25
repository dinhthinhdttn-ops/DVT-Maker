"""Bản đồ: chưa có dữ liệu ranh giới được phép dùng, có đủ quần đảo Hoàng Sa và Trường Sa của Việt Nam.
Khối này ẩn khỏi giao diện cho tới khi có dữ liệu đúng; không vẽ bản đồ thiếu hoặc sai chủ quyền."""
from __future__ import annotations

LABEL = "Bản đồ (chưa có dữ liệu)"
HIDDEN = True
SAMPLE = {"type": "ban_do"}


def draw(kit, o, x, y, w, h, b, t, ta):
    return
