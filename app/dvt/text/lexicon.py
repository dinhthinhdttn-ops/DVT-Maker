"""Từ điển đọc: chữ viết -> cách đọc tiếng Việt.

Dữ liệu gốc nằm ở assets/lexicon/*.txt (mỗi dòng "viết|cách đọc|ghi chú"), anh thêm từ riêng trong
Từ điển đọc (lưu trong settings.json, khóa "user_dict"). Từ của anh luôn được ưu tiên.
"""
from __future__ import annotations

import os
import re
import threading
from dataclasses import dataclass

from .. import paths

CATEGORIES = {
    "don-vi": "Đơn vị đo",
    "tien-te": "Tiền tệ",
    "co-quan-viet-tat": "Cơ quan và viết tắt",
    "tinh-thanh": "Tỉnh, thành Việt Nam",
    "quoc-gia": "Quốc gia",
    "thanh-pho-the-gioi": "Thủ đô, thành phố thế giới",
    "thuong-hieu": "Thương hiệu, ứng dụng, công ty",
    "to-chuc-quoc-te": "Tổ chức quốc tế",
    "nguoi-noi-tieng": "Tên người nước ngoài",
    "tu-muon": "Từ mượn, thuật ngữ",
    "phap-ly-dieu-tra": "Pháp lý, điều tra",
    "chu-cai": "Chữ cái (đánh vần)",
    "cua-anh": "Từ của anh",
}

# Đánh vần chữ cái kiểu tiếng Việt (GDP -> gờ-đê-pê)
LETTERS = {
    "A": "a", "Ă": "á", "Â": "ớ", "B": "bê", "C": "xê", "D": "dê", "Đ": "đê", "E": "e", "Ê": "ê", "F": "ép",
    "G": "gờ", "H": "hát", "I": "i", "J": "giây", "K": "ca", "L": "lờ", "M": "mờ", "N": "nờ", "O": "ô",
    "Ô": "ô", "Ơ": "ơ", "P": "pê", "Q": "quy", "R": "rờ", "S": "ét", "T": "tê", "U": "u", "Ư": "ư",
    "V": "vê", "W": "vê kép", "X": "ích", "Y": "i dài", "Z": "dét",
}

AFTER_NUMBER = {"don-vi"}          # chỉ đọc khi đứng sau con số
SYMBOL_CATS = {"tien-te"}          # ký hiệu tiền: $5, 5$, 5 USD


@dataclass
class Entry:
    key: str
    reading: str
    cat: str
    note: str = ""

    @property
    def ambiguous(self) -> bool:
        n = self.note.lower()
        return "chỉ khi" in n or "khi là" in n or "cũng có thể" in n

    @property
    def case_sensitive(self) -> bool:
        k = self.key
        has_upper = any(c.isupper() for c in k)
        return has_upper and (len(k) <= 6 or k.upper() == k)


def lexicon_dir() -> str:
    return paths.asset_path("lexicon")


_lock = threading.Lock()
_cache: dict = {}


def load_builtin() -> list[Entry]:
    with _lock:
        if "builtin" in _cache:
            return _cache["builtin"]
        out: list[Entry] = []
        d = lexicon_dir()
        if os.path.isdir(d):
            for fn in sorted(os.listdir(d)):
                if not fn.endswith(".txt"):
                    continue
                cat = fn[:-4]
                with open(os.path.join(d, fn), encoding="utf-8") as f:
                    for line in f:
                        line = line.rstrip("\n")
                        if not line.strip() or line.startswith("#"):
                            continue
                        parts = line.split("|")
                        if len(parts) < 2 or not parts[0].strip() or not parts[1].strip():
                            continue
                        out.append(Entry(parts[0].strip(), parts[1].strip(), cat,
                                         parts[2].strip() if len(parts) > 2 else ""))
        for k, v in LETTERS.items():
            out.append(Entry(k, v, "chu-cai", "đọc khi đánh vần chữ viết tắt"))
        _cache["builtin"] = out
        return out


def all_entries(user: dict | None = None) -> list[Entry]:
    ents = list(load_builtin())
    for k, v in (user or {}).items():
        if k.strip() and str(v).strip():
            ents.append(Entry(k.strip(), str(v).strip(), "cua-anh"))
    return ents


class Lexicon:
    """Tra cứu đã dựng sẵn cho bộ chuẩn hóa lời đọc."""

    def __init__(self, user: dict | None = None):
        self.user = {k.strip(): str(v).strip() for k, v in (user or {}).items() if k.strip() and str(v).strip()}
        ents = all_entries(self.user)
        self.entries = ents
        self.units: dict[str, str] = {}
        self.money: dict[str, str] = {}
        self.cs: dict[str, str] = {}      # phân biệt hoa thường
        self.ci: dict[str, str] = {}      # không phân biệt
        self.notes: dict[str, Entry] = {}
        for e in ents:
            if e.cat in AFTER_NUMBER:
                self.units.setdefault(e.key, e.reading)
                continue
            if e.cat in SYMBOL_CATS:
                self.money.setdefault(e.key, e.reading)
                if len(e.key) < 3 or not e.key.isalpha():
                    continue
            if e.cat == "chu-cai" or e.ambiguous or e.reading == e.key:
                self.notes.setdefault(e.key, e)
                continue
            if e.cat == "cua-anh":
                continue
            if e.case_sensitive:
                self.cs.setdefault(e.key, e.reading)
            else:
                self.ci.setdefault(e.key.lower(), e.reading)
        # từ của anh đè lên mọi thứ
        for k, v in self.user.items():
            if any(c.isupper() for c in k):
                self.cs[k] = v
            else:
                self.ci[k.lower()] = v
        self._word_re = self._build(list(self.cs) + list(self.ci))
        self._unit_keys = sorted(self.units, key=len, reverse=True)
        self._money_keys = sorted(self.money, key=len, reverse=True)

    @staticmethod
    def _build(keys: list[str]):
        keys = sorted(set(keys), key=len, reverse=True)
        if not keys:
            return None
        alt = "|".join(re.escape(k) for k in keys)
        return re.compile(r"(?<![\w@./-])(" + alt + r")(?![\w-]|\.\w)", re.IGNORECASE)

    def replace_words(self, text: str) -> str:
        if not self._word_re:
            return text

        def rep(m):
            w = m.group(1)
            if w in self.cs:
                return self.cs[w]
            r = self.ci.get(w.lower())
            if r is None:
                return w
            # khóa phân biệt hoa thường chỉ khớp đúng dạng viết
            return r
        return self._word_re.sub(rep, text)

    def unit_pattern(self) -> str:
        return "|".join(re.escape(k) for k in self._unit_keys)

    def money_pattern(self) -> str:
        return "|".join(re.escape(k) for k in self._money_keys)

    def search(self, q: str, cat: str = "", limit: int = 500) -> list[Entry]:
        q = q.strip().lower()
        out = []
        for e in self.entries:
            if cat and e.cat != cat:
                continue
            if not q or q in e.key.lower() or q in e.reading.lower() or q in e.note.lower():
                out.append(e)
                if len(out) >= limit:
                    break
        return out

    def relevant(self, text: str, limit: int = 80) -> list[Entry]:
        """Các mục từ điển có mặt trong một đoạn văn (để nhắc AI viết đúng cách đọc)."""
        found, seen = [], set()
        for e in self.entries:
            if e.cat in ("chu-cai", "tinh-thanh") or e.key in seen or e.reading == e.key:
                continue
            k = e.key
            if len(k) < 2:
                continue
            pat = r"(?<![\w])" + re.escape(k) + r"(?![\w])"
            flags = 0 if e.case_sensitive else re.IGNORECASE
            if re.search(pat, text, flags):
                seen.add(k)
                found.append(e)
                if len(found) >= limit:
                    break
        return found


def spell(token: str) -> str:
    """Đánh vần một chữ viết tắt lạ: 'XYZ' -> 'ích i dài dét'."""
    out = []
    for c in token:
        if c.upper() in LETTERS:
            out.append(LETTERS[c.upper()])
        elif c.isdigit():
            from .numbers import DIGITS
            out.append(DIGITS[int(c)])
    return "-".join(out) if all(c.isalpha() for c in token) else " ".join(out)


def count() -> int:
    return len(load_builtin())
