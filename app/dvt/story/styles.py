"""Kiểu dựng, tông màu, kiểu camera, kiểu khung, chuyển cảnh, mẫu phối, bộ nhạc và tiếng động."""
from __future__ import annotations

SCENE_STYLES = {
    "desk": {"label": "Bàn hồ sơ", "props": ["folder", "document", "verdict", "stamps", "envelope", "typewriter",
                                               "polaroid", "note", "calendar"],
             "hint": "bìa hồ sơ, biên bản, bản án, con dấu"},
    "board": {"label": "Tường điều tra chỉ đỏ", "props": ["board", "causemap", "polaroid", "note"],
              "hint": "sơ đồ người liên quan, đường dây, nguyên nhân và hệ quả"},
    "map": {"label": "Bản đồ trên bàn", "props": ["map", "timeline", "polaroid", "note"],
            "hint": "địa điểm, đường đi, diễn biến theo vùng"},
    "notebook": {"label": "Sổ tay lật trang", "props": ["notebook", "timeline", "calendar", "polaroid"],
                 "hint": "mốc đời người, nhật ký, dòng thời gian"},
    "screen": {"label": "Màn hình máy tính", "props": ["screen", "chart", "table", "compare"],
               "hint": "tin nhắn, giao dịch, trang web, biểu đồ số liệu"},
    "newsroom": {"label": "Bàn biên tập báo", "props": ["newspaper", "clipping", "polaroid", "note"],
                 "hint": "mẩu báo, tiêu đề, phản ứng dư luận"},
}
STYLE_ORDER = ["desk", "board", "map", "notebook", "screen", "newsroom"]

# tham số ánh sáng/màu từng tông (dùng trong bộ dựng)
TONES = {
    "night_lamp": {"label": "Đêm xanh, đèn bàn vàng", "use": "tông chính",
                   "ambient": (0.30, 0.46, 0.90), "ambient_gain": 0.40, "lamp": (1.18, 0.95, 0.68),
                   "night": (0.42, 0.62, 1.0), "lift": (0.012, 0.022, 0.05), "sat": 1.0, "contrast": 1.0,
                   "mono": 0.0, "sepia": 0.0, "vignette": 0.55, "grain": 0.035},
    "old_brown": {"label": "Hồ sơ nâu cũ", "use": "hồi tưởng, mốc thời gian xa",
                  "ambient": (0.62, 0.48, 0.32), "ambient_gain": 0.45, "lamp": (1.15, 0.98, 0.72),
                  "night": (0.75, 0.55, 0.35), "lift": (0.04, 0.028, 0.012), "sat": 0.75, "contrast": 0.95,
                  "mono": 0.0, "sepia": 0.55, "vignette": 0.62, "grain": 0.05},
    "bw_paper": {"label": "Đen trắng báo cũ", "use": "mẩu báo, tư liệu",
                 "ambient": (0.6, 0.6, 0.6), "ambient_gain": 0.48, "lamp": (1.1, 1.08, 1.02),
                 "night": (0.6, 0.6, 0.6), "lift": (0.025, 0.025, 0.025), "sat": 0.0, "contrast": 1.12,
                 "mono": 1.0, "sepia": 0.0, "vignette": 0.6, "grain": 0.06},
    "court_wood": {"label": "Gỗ ấm phòng xử án", "use": "phiên tòa, tuyên án",
                   "ambient": (0.55, 0.40, 0.28), "ambient_gain": 0.42, "lamp": (1.25, 0.98, 0.66),
                   "night": (0.65, 0.48, 0.32), "lift": (0.03, 0.018, 0.008), "sat": 1.05, "contrast": 1.05,
                   "mono": 0.0, "sepia": 0.15, "vignette": 0.55, "grain": 0.03},
    "red_alert": {"label": "Đỏ cảnh báo", "use": "cú đóng dấu, bước ngoặt",
                  "ambient": (0.70, 0.18, 0.16), "ambient_gain": 0.42, "lamp": (1.25, 0.82, 0.70),
                  "night": (0.85, 0.20, 0.18), "lift": (0.05, 0.008, 0.008), "sat": 1.1, "contrast": 1.12,
                  "mono": 0.0, "sepia": 0.0, "vignette": 0.68, "grain": 0.04},
    "cold_blue": {"label": "Xanh lạnh phòng điều tra", "use": "điều tra, bắt giữ",
                  "ambient": (0.28, 0.50, 0.78), "ambient_gain": 0.46, "lamp": (0.92, 1.02, 1.18),
                  "night": (0.30, 0.55, 0.95), "lift": (0.008, 0.025, 0.045), "sat": 0.85, "contrast": 1.06,
                  "mono": 0.0, "sepia": 0.0, "vignette": 0.58, "grain": 0.035},
}
TONE_ORDER = ["night_lamp", "old_brown", "bw_paper", "court_wood", "red_alert", "cold_blue"]

CAMERAS = {
    "push": "Bay tới rồi đẩy chậm vào",
    "pullback": "Kéo lùi lộ cả bàn",
    "pan": "Lia dọc theo trang giấy",
    "orbit": "Xoay nhẹ quanh đạo cụ",
    "topdown": "Nhìn thẳng từ trên xuống",
    "punch": "Zoom nhanh kèm rung",
}
CAMERA_ORDER = ["push", "pullback", "pan", "orbit", "topdown", "punch"]

FRAMES = {
    "group": "Toàn nhóm đạo cụ",
    "close": "Cận đạo cụ chính",
    "split": "Chia đôi: ảnh và văn bản",
    "photo": "Ảnh lớn chuyển động chậm",
    "title": "Thẻ chữ lớn",
}
FRAME_ORDER = ["group", "close", "split", "photo", "title"]

TRANSITIONS = {"fly": "Camera bay", "flip": "Lật trang", "flash": "Loé sáng", "dip": "Chớp đen"}
TRANSITION_ORDER = ["fly", "flip", "flash", "dip"]

MIXES = {
    "case": {"label": "Vụ án", "styles": ["desk", "board", "newsroom"]},
    "scam": {"label": "Lừa đảo qua mạng", "styles": ["screen", "desk"]},
    "history": {"label": "Lịch sử", "styles": ["map", "notebook", "newsroom"]},
    "bio": {"label": "Tiểu sử", "styles": ["notebook", "desk"]},
    "economy": {"label": "Kinh tế, doanh nghiệp", "styles": ["screen", "board", "newsroom"]},
}
MIX_ORDER = ["case", "scam", "history", "bio", "economy"]

MUSIC_MOODS = {
    "tension": "Hồi hộp (trống nhịp tim)",
    "sad": "Buồn, lắng",
    "explore": "Khám phá",
    "news": "Tin tức, nhịp đều",
    "none": "Không nhạc",
}
MUSIC_ORDER = ["tension", "sad", "explore", "news", "none"]

SFX = {
    "typewriter": "Tiếng máy chữ", "stamp": "Tiếng đóng dấu", "whoosh": "Gió khi camera bay",
    "rain": "Mưa", "siren": "Còi xe", "phone": "Điện thoại reo", "room": "Tiếng nền phòng",
    "paper": "Lật giấy", "clock": "Đồng hồ tích tắc", "keyboard": "Gõ bàn phím",
}

ART_KINDS = {
    "silhouette": "Bóng người", "bank": "Ngân hàng", "house": "Ngôi nhà", "bars": "Song sắt",
    "gavel": "Búa toà", "scale": "Cán cân", "dice": "Xúc xắc", "envelope_cash": "Phong bì tiền",
    "building": "Toà nhà", "car": "Ô tô", "phone": "Điện thoại", "chart": "Biểu đồ", "factory": "Nhà máy",
    "ship": "Tàu", "money": "Tiền", "document": "Giấy tờ",
}

PROP_TYPES = {
    "typewriter": "Trang máy chữ", "folder": "Bìa hồ sơ", "polaroid": "Ảnh polaroid", "note": "Giấy ghi chú",
    "calendar": "Lịch mốc thời gian", "document": "Biên bản / văn bản", "verdict": "Bản án",
    "envelope": "Phong bì / hợp đồng", "stamps": "Khay con dấu", "clipping": "Mẩu báo", "board": "Bảng ghim chỉ đỏ",
    "chart": "Biểu đồ", "table": "Bảng số liệu", "causemap": "Sơ đồ nguyên nhân – hệ quả", "map": "Bản đồ ghim",
    "timeline": "Dòng thời gian", "compare": "Thẻ so sánh", "screen": "Màn hình máy tính",
    "notebook": "Sổ tay", "newspaper": "Trang báo", "photo": "Ảnh của anh", "titlecard": "Thẻ chữ lớn",
}

# mẫu dữ liệu đạo cụ (để người dùng thêm cảnh mới / AI làm theo)
PROP_TEMPLATES = {
    "typewriter": {"type": "typewriter", "text": "Dòng chữ mở đầu\nxuống dòng"},
    "folder": {"type": "folder", "label": "HỒ SƠ", "lines": ["Dòng 1", "Dòng 2"], "stamp": "MẬT"},
    "polaroid": {"type": "polaroid", "art": "silhouette", "caption": "Chú thích"},
    "note": {"type": "note", "title": "GHI CHÚ", "lines": ["Dòng 1", "Dòng 2"]},
    "calendar": {"type": "calendar", "big": "2003", "small": "Tháng 2"},
    "document": {"type": "document", "title": "BIÊN BẢN", "date": "", "lines": ["Nội dung"], "stamp": ""},
    "verdict": {"type": "verdict", "title": "BẢN ÁN", "date": "", "lines": ["Nội dung"], "stamp": "TỬ HÌNH"},
    "envelope": {"type": "envelope", "title": "HỢP ĐỒNG", "lines": ["Bên A", "Bên B"]},
    "stamps": {"type": "stamps", "title": "CON DẤU", "count": 8},
    "clipping": {"type": "clipping", "headline": "Tiêu đề bài báo", "sub": "Tên báo, ngày"},
    "board": {"type": "board", "center": "NHÂN VẬT", "items": ["Liên quan 1", "Liên quan 2", "Liên quan 3"]},
    "chart": {"type": "chart", "title": "Tiêu đề biểu đồ", "kind": "bar", "unit": "tỷ đồng",
              "labels": ["2021", "2022", "2023"], "values": [10, 14, 9], "source": "Nguồn, năm"},
    "table": {"type": "table", "title": "Bảng số liệu", "headers": ["Mục", "Số"], "rows": [["A", "1"], ["B", "2"]],
              "source": "Nguồn, năm"},
    "causemap": {"type": "causemap", "center": "VẤN ĐỀ", "causes": ["Nguyên nhân 1", "Nguyên nhân 2"],
                 "effects": ["Hệ quả 1", "Hệ quả 2"]},
    "map": {"type": "map", "title": "Bản đồ", "pins": [{"name": "Điểm A"}, {"name": "Điểm B"}], "route": True},
    "timeline": {"type": "timeline", "title": "Dòng thời gian", "events": [{"date": "2001", "text": "Mốc 1"},
                                                                       {"date": "2003", "text": "Mốc 2"}]},
    "compare": {"type": "compare", "left": "Trước", "right": "Sau", "left_lines": ["..."], "right_lines": ["..."]},
    "screen": {"type": "screen", "kind": "chat", "title": "Tin nhắn",
               "items": [{"who": "A", "text": "Xin chào"}, {"who": "B", "text": "Chào bạn"}]},
    "notebook": {"type": "notebook", "title": "Nhật ký", "lines": ["Dòng 1", "Dòng 2"]},
    "newspaper": {"type": "newspaper", "name": "TIN TỨC", "headline": "Tiêu đề lớn", "sub": "Dòng phụ"},
    "photo": {"type": "photo", "image": "", "caption": "", "credit": ""},
    "titlecard": {"type": "titlecard", "text": "NĂM 2003", "sub": ""},
}

DEFAULT_DOMAINS = [
    "vnexpress.net", "tuoitre.vn", "thanhnien.vn", "dantri.com.vn", "vietnamnet.vn", "nhandan.vn",
    "baochinhphu.vn", "chinhphu.vn", "vtv.vn", "vov.vn", "cand.com.vn", "congan.com.vn", "plo.vn", "laodong.vn",
    "tienphong.vn", "znews.vn", "vietnamplus.vn", "toaan.gov.vn", "vksndtc.gov.vn", "bocongan.gov.vn",
    "cafef.vn", "vneconomy.vn", "gso.gov.vn", "nso.gov.vn", "sbv.gov.vn", "mof.gov.vn", "qdnd.vn", "sggp.org.vn",
    "hanoimoi.vn", "nld.com.vn", "baotintuc.vn", "vtc.vn", "nguoiduatin.vn", "baophapluat.vn", "kinhtedothi.vn",
    "thoibaotaichinhvietnam.vn", "tapchitaichinh.vn", "quochoi.vn", "moit.gov.vn", "vir.com.vn", "vietnamnews.vn",
    "en.vietnamplus.vn", "baodautu.vn", "thesaigontimes.vn", "bnews.vn", "tinhte.vn", "ictnews.vietnamnet.vn",
]


def domain_ok(url: str, domains: list[str]) -> bool:
    import urllib.parse
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return any(host == d or host.endswith("." + d) for d in domains)


def label(group: str, key: str) -> str:
    table = {"style": SCENE_STYLES, "tone": TONES, "camera": CAMERAS, "frame": FRAMES, "transition": TRANSITIONS,
             "mix": MIXES, "music": MUSIC_MOODS, "prop": PROP_TYPES, "art": ART_KINDS, "sfx": SFX}[group]
    v = table.get(key, key)
    return v["label"] if isinstance(v, dict) else v


NEWS_WORDS = ("báo", "vnexpress", "tuổi trẻ", "thanh niên", "dân trí", "vietnamnet", "znews", "zing", "vtv", "vov",
              "công an nhân dân", "người lao động", "tiền phong", "lao động", "pháp luật", "plo", "toà soạn",
              "tòa soạn", "phóng viên", "ttxvn", "afp", "reuters", "getty", "ap photo")
SENSITIVE_WORDS = ("nạn nhân", "trẻ em", "trẻ nhỏ", "em bé", "cháu bé", "bé gái", "bé trai", "học sinh", "con của",
                   "con gái", "con trai", "vợ của", "chồng của", "người thân", "gia đình bị", "thi thể", "xác",
                   "hiện trường", "máu", "victim", "child", "kid", "body", "corpse", "blood")


def photo_warnings(credit: str, url: str, need: str, prompt: str = "") -> list[str]:
    """Nhắc khi ảnh có thể vướng bản quyền (ảnh báo) hoặc có người không nên lên hình."""
    out = []
    c = f"{credit} {url}".lower()
    if any(w in c for w in NEWS_WORDS) or (url and domain_ok(url, DEFAULT_DOMAINS)):
        out.append("Ảnh của báo thuộc toà soạn hoặc phóng viên. Ghi nguồn không thay cho xin phép, video có thể bị "
                   "khiếu nại bản quyền hoặc bị gỡ. Nên dùng ảnh tự chụp, ảnh kho miễn phí, ảnh có giấy phép.")
    t = f"{need} {prompt}".lower()
    if any(w in t for w in SENSITIVE_WORDS):
        out.append("Cảnh này gợi ý ảnh có nạn nhân, trẻ em, người thân hoặc hiện trường. Không nên dùng ảnh thật "
                   "của những người này; dùng hình minh hoạ hoặc đạo cụ thay thế.")
    return out


BUILTIN_MIXES = dict(MIXES)


def register_custom_mixes(cfg: dict) -> None:
    """Mẫu phối anh tự tạo (Cài đặt lưu ở cfg["custom_mixes"]) được thêm vào danh sách mẫu phối."""
    for k in [k for k in MIXES if k not in BUILTIN_MIXES]:
        del MIXES[k]
    del MIX_ORDER[len(BUILTIN_MIXES):]
    for k, m in (cfg.get("custom_mixes") or {}).items():
        styles = [x for x in (m.get("styles") or []) if x in SCENE_STYLES]
        if styles and m.get("label"):
            MIXES[k] = {"label": m["label"], "styles": styles, "custom": True}
            MIX_ORDER.append(k)


def mix_key_for(label_: str) -> str:
    import re
    import unicodedata
    t = unicodedata.normalize("NFD", label_.lower()).encode("ascii", "ignore").decode()
    return "my_" + (re.sub(r"[^a-z0-9]+", "_", t).strip("_") or "mau")
