"""Kho tư liệu: ảnh, nhạc, tiếng động của anh, có ghi nguồn; dùng lại cho mọi video."""
from __future__ import annotations

import json
import os
import shutil

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QInputDialog, QLineEdit,
                               QListView, QListWidget, QListWidgetItem, QTabWidget, QVBoxLayout)

from ... import paths
from ..base import Page, ask, button, label, thumb
from ..common import open_path
from ..player import Player

KINDS = {"anh": ("Ảnh", "Ảnh (*.png *.jpg *.jpeg *.webp)"),
         "nhac": ("Nhạc nền", "Âm thanh (*.mp3 *.wav *.m4a *.ogg *.flac)"),
         "tiengdong": ("Tiếng động", "Âm thanh (*.mp3 *.wav *.m4a *.ogg *.flac)")}


def kind_dir(kind: str) -> str:
    return paths.sub("Library", kind)


def index_path() -> str:
    return os.path.join(paths.library_dir(), "index.json")


def load_index() -> dict:
    try:
        return json.load(open(index_path(), encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def save_index(d: dict) -> None:
    with open(index_path(), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def items(kind: str) -> list[dict]:
    idx = load_index()
    d = kind_dir(kind)
    out = []
    for f in sorted(os.listdir(d)):
        p = os.path.join(d, f)
        if os.path.isfile(p):
            meta = idx.get(f"{kind}/{f}", {})
            out.append({"path": p, "name": f, "credit": meta.get("credit", ""), "url": meta.get("url", ""),
                        "tags": meta.get("tags", "")})
    return out


def add(kind: str, src: str, credit: str = "", url: str = "", tags: str = "") -> str:
    d = kind_dir(kind)
    name = os.path.basename(src)
    base, ext = os.path.splitext(name)
    k = 1
    while os.path.exists(os.path.join(d, name)):
        name = f"{base}_{k}{ext}"
        k += 1
    dst = os.path.join(d, name)
    shutil.copy2(src, dst)
    idx = load_index()
    idx[f"{kind}/{name}"] = {"credit": credit, "url": url, "tags": tags}
    save_index(idx)
    return dst


def meta_of(path: str) -> dict:
    rel = os.path.relpath(path, paths.library_dir()).replace("\\", "/")
    return load_index().get(rel, {})


class PickImage(QDialog):
    """Chọn một ảnh trong kho."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Chọn ảnh trong kho tư liệu")
        self.resize(900, 600)
        v = QVBoxLayout(self)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Tìm theo tên hoặc thẻ…")
        v.addWidget(self.q)
        self.list = QListWidget()
        self.list.setViewMode(QListView.IconMode)
        self.list.setIconSize(QSize(200, 120))
        self.list.setResizeMode(QListView.Adjust)
        self.list.setSpacing(8)
        v.addWidget(self.list, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Dùng ảnh này")
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.all = items("anh")
        self.q.textChanged.connect(self.fill)
        self.list.itemDoubleClicked.connect(lambda *_: self.accept())
        self.fill()

    def fill(self):
        q = self.q.text().lower().strip()
        self.list.clear()
        for it in self.all:
            if q and q not in (it["name"] + " " + it["tags"]).lower():
                continue
            w = QListWidgetItem(QIcon(thumb(it["path"], 200, 120)), it["name"])
            w.setData(Qt.UserRole, it)
            w.setToolTip(it["credit"] or "Chưa ghi nguồn")
            self.list.addItem(w)

    def chosen(self) -> dict | None:
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None


class AssetsPage(Page):
    need_project = False

    def __init__(self, state):
        super().__init__(state, "Kho tư liệu", "Ảnh, nhạc, tiếng động của anh",
                         "Mỗi tệp nên ghi nguồn (tác giả, trang, giấy phép) để video tự ghi công ở màn hình cuối.")
        self.actions.addWidget(button("＋ Thêm tệp", "Primary", self.add_files))
        self.actions.addWidget(button("Mở thư mục kho", "", lambda: open_path(paths.library_dir())))
        self.tabs = QTabWidget()
        self.lists = {}
        for k, (lb, _) in KINDS.items():
            lw = QListWidget()
            if k == "anh":
                lw.setViewMode(QListView.IconMode)
                lw.setIconSize(QSize(180, 108))
                lw.setResizeMode(QListView.Adjust)
                lw.setSpacing(8)
            lw.itemDoubleClicked.connect(self.open_item)
            self.lists[k] = lw
            self.tabs.addTab(lw, lb)
        self.lay.addWidget(self.tabs, 1)
        row = QHBoxLayout()
        row.addWidget(button("Ghi nguồn cho tệp chọn", "Gold", self.edit_credit))
        row.addWidget(button("Xoá tệp chọn", "Danger", self.remove))
        row.addStretch(1)
        row.addWidget(label("Bấm đúp để xem hoặc nghe thử.", "Muted"))
        self.lay.addLayout(row)

    def kind(self) -> str:
        return list(KINDS)[self.tabs.currentIndex()]

    def reload(self):
        for k, lw in self.lists.items():
            lw.clear()
            for it in items(k):
                text = it["name"] + ("" if it["credit"] else "  (chưa ghi nguồn)")
                w = QListWidgetItem(QIcon(thumb(it["path"], 180, 108)) if k == "anh" else QIcon(), text)
                w.setData(Qt.UserRole, it)
                w.setToolTip(it["credit"] or "Chưa ghi nguồn")
                lw.addItem(w)

    def add_files(self):
        k = self.kind()
        fs, _ = QFileDialog.getOpenFileNames(self, "Thêm " + KINDS[k][0].lower(), "", KINDS[k][1])
        if not fs:
            return
        credit, ok = QInputDialog.getText(self, "Nguồn", "Nguồn / tác giả / giấy phép của các tệp này "
                                                         "(vd: Ảnh: Pexels, Nguyễn Văn A):")
        for f in fs:
            add(k, f, credit.strip() if ok else "")
        self.reload()

    def _cur(self):
        it = self.lists[self.kind()].currentItem()
        return it.data(Qt.UserRole) if it else None

    def edit_credit(self):
        it = self._cur()
        if not it:
            return
        credit, ok = QInputDialog.getText(self, "Nguồn", "Nguồn / tác giả / giấy phép:", text=it["credit"])
        if not ok:
            return
        url, _ = QInputDialog.getText(self, "Link nguồn", "Link trang gốc (không bắt buộc):", text=it["url"])
        idx = load_index()
        key = f"{self.kind()}/{it['name']}"
        idx.setdefault(key, {}).update({"credit": credit.strip(), "url": url.strip()})
        save_index(idx)
        self.reload()

    def remove(self):
        it = self._cur()
        if not it or not ask(self, "Xoá", f"Xoá {it['name']} khỏi kho?"):
            return
        os.remove(it["path"])
        idx = load_index()
        idx.pop(f"{self.kind()}/{it['name']}", None)
        save_index(idx)
        self.reload()

    def open_item(self, w):
        it = w.data(Qt.UserRole)
        if self.kind() == "anh":
            open_path(it["path"])
        else:
            Player.get().play(it["path"])
