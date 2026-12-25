"""Cài đặt: khoá Gemini, nội dung, video và thương hiệu, mô hình AI, thư mục."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog, QHBoxLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QTabWidget, QVBoxLayout,
                               QWidget)

from ... import config as C
from ... import paths
from ...engines import models as M
from ...engines import runtime as RT
from ...engines.runner import run_worker
from ...gemini.limiter import RateLimiter
from ...secure import decrypt, encrypt
from ...story import styles as S
from ..base import Page, button, info, label
from ..common import Bg, open_path
from ..widgets import Card, FieldGrid, InfoButton, field, scroll_page


def _tab(*cards) -> QWidget:
    inner = QWidget()
    v = QVBoxLayout(inner)
    v.setContentsMargins(4, 12, 4, 12)
    v.setSpacing(14)
    for c in cards:
        v.addWidget(c)
    v.addStretch(1)
    return scroll_page(inner)


class ModelRow(QWidget):
    progress = Signal(float, str)

    def __init__(self, m: M.ModelInfo):
        super().__init__()
        self.m = m
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 6, 0, 6)
        top = QHBoxLayout()
        top.addWidget(QLabel(f"<b>{m.label}</b>"))
        top.addWidget(InfoButton(f"{m.note}\n{m.license}\nKhoảng {m.size_mb} MB · cần RAM khoảng {m.ram_gb:g} GB"))
        top.addStretch(1)
        self.state = label("", "Ok")
        top.addWidget(self.state)
        self.btn = button("Tải về", "Primary", self.download)
        top.addWidget(self.btn)
        v.addLayout(top)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setVisible(False)
        v.addWidget(self.bar)
        self.sub = label("", "Muted", True)
        self.sub.setVisible(False)
        v.addWidget(self.sub)
        self.progress.connect(self._on_progress)
        self.refresh()

    def refresh(self):
        ok = M.is_installed(self.m.key) and RT.pack_ready(RT.PACK_OF_KIND[self.m.kind])
        self.state.setText("✓ Đã cài" if ok else "Chưa cài (tự tải khi cần)")
        self.btn.setVisible(not ok)

    def _on_progress(self, f, text):
        self.bar.setVisible(True)
        self.sub.setVisible(True)
        self.bar.setValue(int(f * 1000))
        self.sub.setText(text)

    def download(self):
        self.btn.setEnabled(False)
        m = self.m
        pack = RT.PACK_OF_KIND[m.kind]

        def job():
            RT.ensure([pack], progress=lambda t, f: self.progress.emit(f * 0.3, t))

            def ev(e):
                if e.get("type") == "download" and e.get("total"):
                    self.progress.emit(0.3 + 0.7 * e["done"] / e["total"],
                                       f"{e['done'] / 1e6:,.0f} / {e['total'] / 1e6:,.0f} MB")
            run_worker("download_worker.py", {"sources": [list(s) for s in m.sources()],
                                              "dest": None if m.cache else M.model_dir(m.key)}, on_event=ev, pack=pack)
            M.mark_installed(m.key)
            return True
        t = Bg(job, self)
        t.done.connect(lambda _: (self.bar.setVisible(False), self.sub.setVisible(False), self.btn.setEnabled(True),
                                  self.refresh()))
        t.error.connect(lambda msg: (self.btn.setEnabled(True), self.sub.setText("Lỗi: " + msg[:300])))
        self._t = t.start()


class SettingsPage(Page):
    need_project = False

    def __init__(self, state):
        super().__init__(state, "Công cụ", "Cài đặt", "Mọi thay đổi được lưu ngay khi anh bấm Lưu.")
        self.saved = label("", "Ok")
        self.actions.addWidget(self.saved)
        self.actions.addWidget(button("Lưu", "Primary", self.save))
        cfg = state.cfg
        self.tabs = QTabWidget()
        self.lay.addWidget(self.tabs, 1)

        # ---------------------------------------------------------- nhà cung cấp AI
        g = cfg["gemini"]
        pc = Card("Nhà cung cấp AI", "Gemini: dán khoá Gemini của anh. AI Gateway: gọi Gemini qua cổng dùng chung "
                                     "của anh bằng khoá gw riêng cho DVT Maker, không cần giữ khoá Gemini trên máy.")
        self.provider = QComboBox()
        self.provider.addItem("Gemini (nhập khoá trực tiếp)", "gemini")
        self.provider.addItem("AI Gateway (cổng dùng chung, khoá gw-…)", "gateway")
        self.provider.setCurrentIndex(max(0, self.provider.findData(g.get("provider", "gemini"))))
        pc.lay.addWidget(field("Dùng", self.provider))
        self.media_ai = QComboBox()
        self.media_ai.addItem("Theo lựa chọn ở trên", "")
        self.media_ai.addItem("Khoá Gemini", "gemini")
        self.media_ai.addItem("AI Gateway", "gateway")
        self.media_ai.setCurrentIndex(max(0, self.media_ai.findData((cfg.get("media") or {}).get("ai", ""))))
        pc.lay.addWidget(field("AI xem và ghép ảnh (Video thuyết minh)", self.media_ai,
                               "Dùng cho việc AI xem ảnh, ghép ảnh với lời bình và tìm vùng chữ trên bìa. Có thể "
                               "dùng nguồn khác với việc viết kịch bản, ví dụ viết bằng cổng, xem ảnh bằng khoá riêng."))
        gw = cfg.setdefault("gateway", {})
        self.gw_card = Card("AI Gateway", "Địa chỉ cổng lấy ở đầu trang quản lý cổng. Khoá gw tạo riêng cho DVT Maker "
                                          "ở mục Phần mềm kết nối. Khoá được mã hoá bằng tài khoản Windows của anh.")
        gg = FieldGrid(2)
        self.gw_url = QLineEdit(gw.get("url", ""))
        self.gw_url.setPlaceholderText("https://script.google.com/macros/s/…/exec")
        gg.add(field("Địa chỉ cổng", self.gw_url))
        self.gw_key = QLineEdit()
        self.gw_key.setEchoMode(QLineEdit.Password)
        self._gw_saved = decrypt(gw.get("key_enc", "")) if gw.get("key_enc") else ""
        self._gw_placeholder()
        gg.add(field("Khoá API (gw)", self.gw_key, "Để trống thì giữ khoá đã lưu."))
        mw = QWidget()
        mh = QHBoxLayout(mw)
        mh.setContentsMargins(0, 0, 0, 0)
        self.gw_model = QComboBox()
        mh.addWidget(self.gw_model, 1)
        mh.addWidget(button("Tải danh sách model", "", self.gw_models))
        gg.add(field("Model", mw, "Để Mặc định của cổng: dùng model cổng đặt sẵn. Cổng không tự đổi model."))
        self.gw_card.lay.addWidget(gg)
        grow = QHBoxLayout()
        grow.addWidget(button("Kiểm tra kết nối", "Gold", self.gw_health))
        self.gw_state = label("", "Muted", True)
        grow.addWidget(self.gw_state, 1)
        self.gw_card.lay.addLayout(grow)
        self._fill_gw_models(gw.get("models") or [], gw.get("default_model", ""))
        self.provider.currentIndexChanged.connect(self._provider_changed)

        # ---------------------------------------------------------- Gemini
        gc = Card("Khoá Gemini", "Lấy khoá miễn phí ở Google AI Studio (aistudio.google.com), mục Get API key. "
                                 "Khoá được mã hoá bằng tài khoản Windows của anh.")
        row = QHBoxLayout()
        self.key = QLineEdit(decrypt(g.get("key_enc", "")) if g.get("key_enc") else "")
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText("Dán khoá Gemini vào đây")
        row.addWidget(self.key, 1)
        show = QCheckBox("Hiện")
        show.toggled.connect(lambda on: self.key.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        row.addWidget(show)
        row.addWidget(button("Kiểm khoá", "Gold", self.test_key))
        gc.lay.addLayout(row)
        self.key_state = label("", "Muted", True)
        gc.lay.addWidget(self.key_state)
        grid = FieldGrid(2)
        self.m_write = QComboBox()
        self.m_fast = QComboBox()
        grid.add(field("Mô hình viết kịch bản", self.m_write, "Để Tự chọn: tool chọn bản Flash mới nhất, "
                                                               "hết lượt thì tự đổi sang mô hình dự phòng."))
        grid.add(field("Mô hình việc nhanh", self.m_fast))
        gc.lay.addWidget(grid)
        self.search = QCheckBox("Cho Gemini tìm nguồn trên Google (báo chí, cơ quan nhà nước)")
        self.search.setChecked(bool(g.get("search", True)))
        gc.lay.addWidget(self.search)
        lc = Card("Giới hạn lượt gọi", "Gói miễn phí có giới hạn mỗi phút và mỗi ngày. Tool tự chờ khi gần chạm.")
        lg = FieldGrid(4)
        self.rpm = QSpinBox()
        self.rpm.setRange(1, 1000)
        self.rpm.setValue(int(g.get("rpm", 10)))
        self.rpd = QSpinBox()
        self.rpd.setRange(1, 100000)
        self.rpd.setValue(int(g.get("rpd", 250)))
        self.retries = QSpinBox()
        self.retries.setRange(0, 10)
        self.retries.setValue(int(g.get("retries", 5)))
        self.backoff = QSpinBox()
        self.backoff.setRange(1, 120)
        self.backoff.setValue(int(g.get("backoff", 5)))
        lg.add(field("Lượt mỗi phút", self.rpm))
        lg.add(field("Lượt mỗi ngày", self.rpd))
        lg.add(field("Thử lại khi lỗi", self.retries))
        lg.add(field("Chờ giữa hai lần (giây)", self.backoff))
        lc.lay.addWidget(lg)
        self.usage = QProgressBar()
        self.usage.setRange(0, 1000)
        lc.lay.addWidget(self.usage)
        self.usage_lbl = label("", "Muted")
        lc.lay.addWidget(self.usage_lbl)
        self.gem_cards = (gc, lc)
        self.tabs.addTab(_tab(pc, self.gw_card, gc, lc), "AI")
        self._fill_models(g.get("models") or [])
        self._provider_changed()

        # ---------------------------------------------------------- nội dung
        ct = cfg["content"]
        cc = Card("Nội dung mặc định")
        cg = FieldGrid(3)
        self.minutes = QSpinBox()
        self.minutes.setRange(3, 10)
        self.minutes.setSuffix(" phút")
        self.minutes.setValue(int(ct.get("minutes", 5)))
        self.mode = QComboBox()
        self.mode.addItem("Vụ án", "case")
        self.mode.addItem("Phân tích", "analysis")
        self.mode.setCurrentIndex(max(0, self.mode.findData(ct.get("mode", "case"))))
        self.tone = QComboBox()
        for k in S.TONE_ORDER:
            self.tone.addItem(S.label("tone", k), k)
        self.tone.setCurrentIndex(max(0, self.tone.findData(ct.get("tone"))))
        self.num = QComboBox()
        self.num.addItem("nghìn (miền Bắc)", "nghin")
        self.num.addItem("ngàn (miền Nam)", "ngan")
        self.num.setCurrentIndex(max(0, self.num.findData(ct.get("number_style", "nghin"))))
        cg.add(field("Độ dài video", self.minutes))
        cg.add(field("Loại video", self.mode))
        cg.add(field("Tông màu", self.tone))
        cg.add(field("Đọc số 1.000", self.num))
        cc.lay.addWidget(cg)
        self.cta = QLineEdit(ct.get("cta", ""))
        cc.lay.addWidget(field("Lời kêu gọi cuối video", self.cta))
        dc = Card("Trang tin anh tin cậy thêm",
                  "Ngoài danh sách có sẵn (báo lớn, cổng thông tin chính phủ, toà án, công an). Mỗi dòng một tên miền.")
        self.domains = QPlainTextEdit("\n".join(ct.get("domains") or []))
        self.domains.setMaximumHeight(120)
        dc.lay.addWidget(self.domains)
        dc.lay.addWidget(label("Có sẵn: " + ", ".join(S.DEFAULT_DOMAINS), "Muted", True))
        self.tabs.addTab(_tab(cc, dc), "Nội dung")

        # ---------------------------------------------------------- video, thương hiệu
        v, b = cfg["video"], cfg["brand"]
        vc = Card("Video")
        vg = FieldGrid(3)
        self.fps = QComboBox()
        for f in (24, 25, 30):
            self.fps.addItem(f"{f} khung/giây", f)
        self.fps.setCurrentIndex(max(0, self.fps.findData(int(v.get("fps", 30)))))
        self.crf = QSpinBox()
        self.crf.setRange(16, 28)
        self.crf.setValue(int(v.get("crf", 20)))
        self.workers = QSpinBox()
        self.workers.setRange(0, 32)
        self.workers.setSpecialValueText("Tự động")
        self.workers.setValue(int(v.get("workers", 0)))
        self.lufs = QDoubleSpinBox()
        self.lufs.setRange(-23, -9)
        self.lufs.setValue(float(v.get("lufs", -14)))
        self.lufs.setSuffix(" LUFS")
        vg.add(field("Số khung mỗi giây", self.fps))
        vg.add(field("Nén (thấp = đẹp hơn, nặng hơn)", self.crf))
        vg.add(field("Số tiến trình dựng song song", self.workers))
        vg.add(field("Độ to chuẩn YouTube", self.lufs))
        vc.lay.addWidget(vg)
        self.whisper = QCheckBox("Whisper nghe lại giọng đọc, tô đỏ câu đọc sai")
        self.whisper.setChecked(bool(cfg["whisper"].get("enabled", True)))
        vc.lay.addWidget(self.whisper)
        self.ai_fill = QCheckBox("AI tự vẽ ảnh minh hoạ cho cảnh chưa có ảnh (không vẽ mặt người thật)")
        self.ai_fill.setChecked(bool(cfg["image"].get("ai_fill", True)))
        vc.lay.addWidget(self.ai_fill)
        bc = Card("Thương hiệu kênh")
        bg = FieldGrid(2)
        self.channel = QLineEdit(b.get("channel", ""))
        bg.add(field("Tên kênh", self.channel))
        lrow = QWidget()
        lh = QHBoxLayout(lrow)
        lh.setContentsMargins(0, 0, 0, 0)
        self.logo = QLineEdit(b.get("logo", ""))
        lh.addWidget(self.logo, 1)
        lh.addWidget(button("Chọn", "", self.pick_logo))
        bg.add(field("Logo (PNG nền trong)", lrow))
        self.logo_pos = QComboBox()
        for k, t in (("top_right", "Góc trên phải"), ("top_left", "Góc trên trái"), ("bottom_right", "Góc dưới phải")):
            self.logo_pos.addItem(t, k)
        self.logo_pos.setCurrentIndex(max(0, self.logo_pos.findData(b.get("logo_pos", "top_right"))))
        bg.add(field("Vị trí logo", self.logo_pos))
        self.bookends = {}
        for k, t in (("intro", "Đoạn mở đầu kênh (video, gắn trước mọi video)"),
                     ("outro", "Đoạn kết kênh (video, gắn sau mọi video)")):
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            e = QLineEdit(b.get(k, ""))
            e.setPlaceholderText("Để trống nếu không dùng")
            h.addWidget(e, 1)
            h.addWidget(button("Chọn", "", lambda _=False, e=e: self.pick_clip(e)))
            h.addWidget(button("Bỏ", "", lambda _=False, e=e: e.clear()))
            self.bookends[k] = e
            bg.add(field(t, w))
        crow = QWidget()
        ch = QHBoxLayout(crow)
        ch.setContentsMargins(0, 0, 0, 0)
        self.colors = {}
        for k, t in (("accent", "Màu nhấn"), ("lamp", "Màu đèn")):
            btn = QPushButton(b.get(k, "#d7263d"))
            btn.clicked.connect(lambda _=False, k=k: self.pick_color(k))
            self.colors[k] = btn
            self._paint(btn)
            ch.addWidget(QLabel(t))
            ch.addWidget(btn)
        bg.add(field("Màu", crow))
        bc.lay.addWidget(bg)
        self.tabs.addTab(_tab(vc, bc), "Video và kênh")

        # ---------------------------------------------------------- mô hình
        mc = Card("Mô hình AI chạy trên máy", "Tải một lần, dùng không cần mạng. Nếu chưa tải, tool tự tải "
                                              "khi anh bấm Đọc giọng hoặc AI vẽ ảnh lần đầu.")
        self.rows = []
        for m in M.MODELS:
            r = ModelRow(m)
            self.rows.append(r)
            mc.lay.addWidget(r)
        mc.lay.addWidget(label(f"Máy này: {M.cpu_threads()} luồng CPU, RAM khoảng {M.total_ram_gb():.0f} GB", "Muted"))
        self.tabs.addTab(_tab(mc), "Mô hình AI")

        # ---------------------------------------------------------- thư mục
        fc = Card("Thư mục")
        r1 = QHBoxLayout()
        self.root = QLineEdit(paths.data_root())
        self.root.setReadOnly(True)
        r1.addWidget(self.root, 1)
        r1.addWidget(button("Đổi", "", self.change_root))
        r1.addWidget(button("Mở", "", lambda: open_path(paths.data_root())))
        fc.lay.addWidget(field("Dữ liệu (mô hình, dự án, thư viện)", self._wrap(r1)))
        r2 = QHBoxLayout()
        self.out = QLineEdit(C.output_root(cfg))
        r2.addWidget(self.out, 1)
        r2.addWidget(button("Đổi", "", self.change_out))
        r2.addWidget(button("Mở", "", lambda: open_path(self.out.text())))
        fc.lay.addWidget(field("Nơi lưu video xuất ra", self._wrap(r2)))
        self.tabs.addTab(_tab(fc), "Thư mục")

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_usage)
        self.timer.start(5000)
        self.refresh_usage()

    @staticmethod
    def _wrap(lay):
        w = QWidget()
        lay.setContentsMargins(0, 0, 0, 0)
        w.setLayout(lay)
        return w

    def reload(self):
        for r in self.rows:
            r.refresh()

    # ------------------------------------------------------------ AI Gateway
    def _provider_changed(self, *_):
        gw = self.provider.currentData() == "gateway"
        self.gw_card.setVisible(gw)
        for c in self.gem_cards:
            c.setVisible(not gw)

    def _gw_placeholder(self):
        from ...gemini.gateway import masked
        self.gw_key.clear()
        self.gw_key.setPlaceholderText(("Đã lưu: " + masked(self._gw_saved) + " · nhập khoá mới để thay")
                                       if self._gw_saved else "gw-… (gw- và 64 ký tự)")

    def _fill_gw_models(self, models, default=""):
        cur = (self.state.cfg.get("gateway") or {}).get("model", "")
        if self.gw_model.count():
            cur = self.gw_model.currentData() or ""
        self.gw_model.clear()
        self.gw_model.addItem("Mặc định của cổng" + (f" ({default})" if default else ""), "")
        for m in models:
            self.gw_model.addItem(m["id"] + (f" · {m['name']}" if m.get("name") and m["name"] != m["id"] else ""),
                                  m["id"])
        if cur and self.gw_model.findData(cur) < 0:
            self.gw_model.addItem(cur, cur)
        self.gw_model.setCurrentIndex(max(0, self.gw_model.findData(cur)))

    def _gw_client(self):
        from ...gemini.gateway import GatewayGemini, valid_key
        k = self.gw_key.text().strip() or self._gw_saved
        if self.gw_key.text().strip() and not valid_key(k):
            raise ValueError("Khoá gw phải có dạng gw- và 64 ký tự 0-9, a-f.")
        return GatewayGemini(self.gw_url.text().strip(), k)

    def _gw_run(self, fn, ok):
        self.gw_state.setObjectName("Muted")
        self.gw_state.setText("Đang hỏi cổng…")
        self.gw_state.style().polish(self.gw_state)
        try:
            cli = self._gw_client()
        except Exception as e:  # noqa: BLE001
            self._gw_bad(str(e))
            return
        t = Bg(lambda: fn(cli), self)
        t.done.connect(ok)
        t.error.connect(self._gw_bad)
        self._gt = t.start()

    def _gw_bad(self, msg):
        self.gw_state.setObjectName("Err")
        self.gw_state.setText("✕ " + msg[:240])
        self.gw_state.style().polish(self.gw_state)

    def _gw_good(self, msg):
        self.gw_state.setObjectName("Ok")
        self.gw_state.setText("✓ " + msg)
        self.gw_state.style().polish(self.gw_state)

    def gw_health(self):
        def ok(h):
            self._gw_good(f"Kết nối được. Cổng có {h['alive']} khoá đang sống ({h['enabled']} khoá bật, "
                          f"tổng {h['total']}).")
        self._gw_run(lambda c: c.health(), ok)

    def gw_models(self):
        def ok(res):
            models, default = res
            gw = self.state.cfg.setdefault("gateway", {})
            gw["models"], gw["default_model"] = models, default
            self._fill_gw_models(models, default)
            self._gw_good(f"Cổng có {len(models)} model" + (f", mặc định {default}." if default else "."))
        self._gw_run(lambda c: (c.list_models(), c.default_model), ok)

    # ------------------------------------------------------------ Gemini
    def _fill_models(self, models):
        g = self.state.cfg["gemini"]
        for cb, key in ((self.m_write, "model_write"), (self.m_fast, "model_fast")):
            cur = g.get(key, "")
            cb.clear()
            cb.addItem("Tự chọn", "")
            for m in models:
                cb.addItem(m["id"], m["id"])
            if cur and cb.findData(cur) < 0:
                cb.addItem(cur, cur)
            cb.setCurrentIndex(max(0, cb.findData(cur)))

    def _gem(self):
        from ...gemini.client import Gemini
        lim = RateLimiter(os.path.join(paths.data_root(), "gemini_usage.json"), self.rpm.value(), self.rpd.value())
        return Gemini(self.key.text().strip(), lim, retries=1, backoff=2)

    def test_key(self):
        if not self.key.text().strip():
            self.key_state.setText("Anh dán khoá vào ô trước.")
            return
        self.key_state.setText("Đang kiểm…")

        def ok(models):
            self.key_state.setObjectName("Ok")
            self.key_state.setText(f"✓ Khoá dùng được, thấy {len(models)} mô hình.")
            self.key_state.style().polish(self.key_state)
            self.state.cfg["gemini"]["models"] = models
            self._fill_models(models)
            self.save()

        def bad(msg):
            self.key_state.setObjectName("Err")
            self.key_state.setText("✕ Khoá không dùng được hoặc không có mạng: " + msg[:200])
            self.key_state.style().polish(self.key_state)
        t = Bg(lambda: self._gem().list_models(), self)
        t.done.connect(ok)
        t.error.connect(bad)
        self._t = t.start()

    def refresh_usage(self):
        try:
            lim = RateLimiter(os.path.join(paths.data_root(), "gemini_usage.json"), self.rpm.value(), self.rpd.value())
            s = lim.status()
            n, mx = s.get("day", 0), max(1, s.get("rpd", self.rpd.value()))
            self.usage.setValue(int(1000 * min(1, n / mx)))
            self.usage_lbl.setText(f"Hôm nay đã dùng {n}/{mx} lượt · phút này {s.get('minute', 0)}/{s.get('rpm')}")
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ chọn tệp, màu
    def _paint(self, btn):
        btn.setStyleSheet(f"QPushButton {{ border-left: 1.4em solid {btn.text()}; }}")

    def pick_color(self, k):
        c = QColorDialog.getColor(QColor(self.colors[k].text()), self)
        if c.isValid():
            self.colors[k].setText(c.name())
            self._paint(self.colors[k])

    def pick_clip(self, edit):
        f, _ = QFileDialog.getOpenFileName(self, "Chọn video", "", "Video (*.mp4 *.mov *.mkv *.webm *.avi)")
        if f:
            edit.setText(f)

    def pick_logo(self):
        f, _ = QFileDialog.getOpenFileName(self, "Chọn logo", "", "Ảnh (*.png *.jpg *.webp)")
        if f:
            self.logo.setText(f)

    def change_root(self):
        d = QFileDialog.getExistingDirectory(self, "Thư mục dữ liệu", self.root.text())
        if d:
            if not os.path.basename(d).lower().startswith("dvt"):
                d = os.path.join(d, paths.APP_NAME)
            paths.set_data_root(d)
            self.root.setText(d)
            info(self, "Thư mục dữ liệu", "Anh mở lại tool để dùng thư mục mới.")

    def change_out(self):
        d = QFileDialog.getExistingDirectory(self, "Nơi lưu video", self.out.text())
        if d:
            self.out.setText(d)

    # ------------------------------------------------------------ lưu
    def save(self):
        cfg = self.state.cfg
        g = cfg["gemini"]
        k = self.key.text().strip()
        g["key_enc"] = encrypt(k) if k else ""
        g["model_write"] = self.m_write.currentData() or ""
        g["model_fast"] = self.m_fast.currentData() or ""
        g["search"] = self.search.isChecked()
        g["rpm"], g["rpd"] = self.rpm.value(), self.rpd.value()
        g["retries"], g["backoff"] = self.retries.value(), self.backoff.value()
        g["provider"] = self.provider.currentData() or "gemini"
        cfg.setdefault("media", {})["ai"] = self.media_ai.currentData() or ""
        gw = cfg.setdefault("gateway", {})
        from ...gemini.gateway import valid_key, valid_url
        warn = []
        url = self.gw_url.text().strip()
        if url and not valid_url(url):
            warn.append("Địa chỉ cổng phải bắt đầu bằng https:// (dạng https://script.google.com/macros/s/…/exec), "
                        "chưa lưu địa chỉ này.")
        else:
            gw["url"] = url
        newk = self.gw_key.text().strip()
        if newk and not valid_key(newk):
            warn.append("Khoá gw phải có dạng gw- và 64 ký tự 0-9, a-f, chưa lưu khoá này.")
        elif newk:
            gw["key_enc"] = encrypt(newk)
            self._gw_saved = newk
            self._gw_placeholder()
        gw["model"] = self.gw_model.currentData() or ""
        if "gateway" in (g["provider"], cfg["media"]["ai"]) and not (gw.get("url") and gw.get("key_enc")):
            warn.append("Anh nhập đủ địa chỉ cổng và khoá gw để dùng AI Gateway.")
        ct = cfg["content"]
        ct["minutes"] = self.minutes.value()
        ct["mode"] = self.mode.currentData()
        ct["tone"] = self.tone.currentData()
        ct["number_style"] = self.num.currentData()
        ct["cta"] = self.cta.text().strip()
        ct["domains"] = [x.strip() for x in self.domains.toPlainText().splitlines() if x.strip()]
        v = cfg["video"]
        v["fps"] = self.fps.currentData()
        v["crf"] = self.crf.value()
        v["workers"] = self.workers.value()
        v["lufs"] = self.lufs.value()
        cfg["whisper"]["enabled"] = self.whisper.isChecked()
        cfg["image"]["ai_fill"] = self.ai_fill.isChecked()
        b = cfg["brand"]
        b["channel"] = self.channel.text().strip()
        b["logo"] = self.logo.text().strip()
        b["logo_pos"] = self.logo_pos.currentData()
        for k, e in self.bookends.items():
            b[k] = e.text().strip()
        for kk, btn in self.colors.items():
            b[kk] = btn.text()
        out = self.out.text().strip()
        cfg["output_root"] = "" if out == paths.videos_dir() else out
        self.state.save_cfg()
        if warn:
            info(self, "AI Gateway", "\n".join(warn))
        self.saved.setText("✓ Đã lưu")
        QTimer.singleShot(3000, lambda: self.saved.setText(""))
