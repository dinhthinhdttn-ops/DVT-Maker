"""Lớp "Đọc chính xác lời thoại": biến chữ hiển thị thành chữ để đọc.

Chữ hiển thị (trên phụ đề, đạo cụ) giữ nguyên số và ký hiệu; chữ đọc thì viết hết thành lời:
số, số thập phân (dấu phẩy kiểu Việt), phần trăm, tiền, ngày tháng, giờ, năm, thế kỷ La Mã,
số điện thoại và biển số đọc từng số, đơn vị đo theo ngữ cảnh, chữ viết tắt, từ mượn.
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from . import numbers as N
from .lexicon import LETTERS, Lexicon, spell

ROMAN_CTX = (r"thế kỷ|thế kỉ|khóa|khoá|đại hội|chiến tranh thế giới|thế chiến|quý|kỳ họp|kì họp|phần|chương|"
             r"tập|hồi|mục|điều|hạng|cấp|đợt|giai đoạn|vua|hoàng đế|giáo hoàng|nhóm|loại|vòng|lần|số|"
             r"quân khu|quân đoàn|sư đoàn|trung đoàn|tiểu đoàn|thứ")

NUM = r"\d+(?:[.,]\d+)*"


@lru_cache(maxsize=8)
def _lex(user_key: tuple) -> Lexicon:
    return Lexicon(dict(user_key))


def lexicon(user: dict | None = None) -> Lexicon:
    return _lex(tuple(sorted((user or {}).items())))


def parse_number(s: str) -> tuple[str, str] | None:
    """'1.234.567' -> ('1234567',''), '3,5' -> ('3','5'), '1.5' -> ('1','5'). None nếu không phải số."""
    s = s.strip()
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        return s.replace(".", ""), ""
    if re.fullmatch(r"\d{1,3}(\.\d{3})+,\d+", s):
        a, b = s.split(",")
        return a.replace(".", ""), b
    if re.fullmatch(r"\d{1,3}(,\d{3}){2,}", s):           # 1,000,000 kiểu Anh
        return s.replace(",", ""), ""
    if re.fullmatch(r"\d{1,3}(,\d{3})+\.\d+", s):         # 1,234.5 kiểu Anh
        a, b = s.split(".")
        return a.replace(",", ""), b
    if re.fullmatch(r"\d+,\d+", s):
        a, b = s.split(",")
        return a, b
    if re.fullmatch(r"\d+\.\d{1,2}", s):                  # 1.5 kiểu Anh (không phải nhóm nghìn)
        a, b = s.split(".")
        return a, b
    if re.fullmatch(r"\d+", s):
        return s, ""
    return None


def say_number(s: str, thousand: str = "nghìn") -> str:
    p = parse_number(s)
    if not p:
        return s
    a, b = p
    if len(a) > 1 and a.startswith("0") and not b:
        return N.read_digits(a)
    return N.read_decimal(a, b, thousand) if b else N.read_int(int(a), thousand)


class Normalizer:
    def __init__(self, user_dict: dict | None = None, thousand: str = "nghìn"):
        self.lex = lexicon(user_dict)
        self.k = "ngàn" if thousand in ("ngan", "ngàn") else "nghìn"
        u = self.lex.unit_pattern()
        m = self.lex.money_pattern()
        self.re_unit = re.compile(r"(?<![\w.,])(" + NUM + r")\s?(" + u + r")(?![\wÀ-ỹ²³])") if u else None
        self.re_money_after = re.compile(r"(?<![\w.,])(" + NUM + r")\s?(" + m + r")(?![\wÀ-ỹ])") if m else None
        sym = [k for k in self.lex.money if not k.isalnum() and len(k) <= 3]
        self.re_money_before = (re.compile(r"(" + "|".join(re.escape(k) for k in sorted(sym, key=len, reverse=True))
                                           + r")\s?(" + NUM + r")(\s?(?:tỷ|triệu|nghìn|ngàn|tỉ))?") if sym else None)

    # ------------------------------------------------------------------ steps
    def n(self, s: str) -> str:
        return say_number(s, self.k)

    def _phones(self, t: str) -> str:
        def rep(m):
            raw = re.sub(r"\D", "", m.group(0))
            if m.group(0).startswith("+84"):
                raw = "0" + raw[2:]
            groups = [raw[:4], raw[4:7], raw[7:]] if len(raw) == 10 else [raw[:3], raw[3:6], raw[6:]]
            return ", ".join(N.read_digits(g) for g in groups if g)
        return re.sub(r"(?<!\d)(?:\+84|0)(?:[\s.]?\d){9,10}(?!\d)", rep, t)

    def _plates(self, t: str) -> str:
        def rep(m):
            prov, ser, num = m.group(1), m.group(2), m.group(3)
            series = " ".join(LETTERS.get(c, c) if c.isalpha() else N.DIGITS[int(c)] for c in ser)
            digits = re.sub(r"\D", "", num)
            return f"{N.read_digits(prov)} {series}, {N.read_digits(digits)}"
        return re.sub(r"(?<![\w])(\d{2})([A-Z]{1,2}\d?)\s?-\s?(\d{3}\.?\d{2}|\d{4})(?![\w])", rep, t)

    def _dates(self, t: str) -> str:
        def dmy(m):
            d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
            if not (1 <= d <= 31 and 1 <= mo <= 12):
                return m.group(0)
            pre = "" if re.search(r"ngày\s*$", t[max(0, m.start() - 6):m.start()], re.I) else "ngày "
            return f"{pre}{N.read_int(d, self.k)} tháng {N.month_name(mo)} năm {N.read_int(int(y), self.k)}"
        t = re.sub(r"(?<![\d/.-])(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?![\d/.-])", dmy, t)

        def my(m):
            mo, y = int(m.group(2)), m.group(3)
            if not 1 <= mo <= 12:
                return m.group(0)
            return f"{m.group(1)} {N.month_name(mo)} năm {N.read_int(int(y), self.k)}"
        t = re.sub(r"(tháng)\s+(\d{1,2})[/.-](\d{4})(?![\d])", my, t, flags=re.I)
        t = re.sub(r"(?<![\w/])(\d{1,2})/(\d{4})(?![\d/])",
                   lambda m: (f"tháng {N.month_name(int(m.group(1)))} năm {N.read_int(int(m.group(2)), self.k)}"
                              if 1 <= int(m.group(1)) <= 12 else m.group(0)), t)

        def dm(m):
            d, mo = int(m.group(2)), int(m.group(3))
            if not (1 <= d <= 31 and 1 <= mo <= 12):
                return m.group(0)
            return f"{m.group(1)} {N.read_int(d, self.k)} tháng {N.month_name(mo)}"
        t = re.sub(r"(ngày|hôm|sáng|trưa|chiều|tối|đêm|rạng sáng)\s+(\d{1,2})[/.-](\d{1,2})(?![\d/.-])", dm, t,
                   flags=re.I)
        t = re.sub(r"(tháng)\s+(\d{1,2})(?![\d/.,])",
                   lambda m: f"{m.group(1)} {N.month_name(int(m.group(2)))}" if 1 <= int(m.group(2)) <= 12
                   else m.group(0), t, flags=re.I)
        return t

    def _times(self, t: str) -> str:
        def hm(m):
            h, mi = int(m.group(1)), m.group(2)
            if h > 24:
                return m.group(0)
            out = f"{N.read_int(h, self.k)} giờ"
            if mi and int(mi):
                out += f" {N.read_int(int(mi), self.k)} phút"
            elif mi == "00" and m.group(0).count(":"):
                pass
            return out
        t = re.sub(r"(?<![\w.,:])(\d{1,2})[hg:](\d{2})(?:'|’|p|ph|phút)?(?![\d:])", hm, t)
        t = re.sub(r"(?<![\w.,:])(\d{1,2})\s?(?:h|giờ)(?![\w])",
                   lambda m: f"{N.read_int(int(m.group(1)), self.k)} giờ" if int(m.group(1)) <= 24 else m.group(0), t)
        return t

    def _roman(self, t: str) -> str:
        def rep(m):
            v = N.roman_to_int(m.group(2))
            if not v or v > 100:
                return m.group(0)
            word = m.group(1)
            if word.lower() == "thứ":
                return f"{word} {N.ordinal(v, self.k)}"
            if word.lower().startswith("quý") and v == 4:
                return f"{word} bốn"
            return f"{word} {N.read_int(v, self.k)}"
        t = re.sub(r"(?i)\b(" + ROMAN_CTX + r")\s+([IVXLC]{1,7})(?![\w])", lambda m: rep(m) if m.group(2).isupper()
                   else m.group(0), t)
        # tên vua/giáo hoàng nước ngoài: "Louis XIV", "Leo XIV"
        t = re.sub(r"\b([A-ZĐ][a-zà-ỹ]+)\s+([IVX]{2,6})(?![\w])",
                   lambda m: f"{m.group(1)} {N.read_int(N.roman_to_int(m.group(2)), self.k)}"
                   if N.roman_to_int(m.group(2)) else m.group(0), t)
        return t

    def _ordinals(self, t: str) -> str:
        return re.sub(r"(?i)\b(thứ|hạng)\s+(\d{1,3})(?![\d.,])",
                      lambda m: f"{m.group(1)} {N.ordinal(int(m.group(2)), self.k)}" if m.group(1).lower() == "thứ"
                      else f"{m.group(1)} {N.read_int(int(m.group(2)), self.k)}", t)

    def _ranges(self, t: str) -> str:
        return re.sub(r"(?<![\w.,/-])(" + NUM + r")\s?[-–—]\s?(" + NUM + r")(?![\w/-]|[.,]\d)",
                      lambda m: f"{m.group(1)} đến {m.group(2)}", t)

    PER = ("năm|tháng|quý|tuần|ngày|giờ|phút|giây|người|lượt|tấn|kg|lít|km|ha|hộ|xe|căn|m2|tháng")

    def _slashes(self, t: str) -> str:
        # "/năm" -> "mỗi năm"; "quý bốn/2024" -> "quý bốn năm 2024"; "1/3" -> "một phần ba"
        t = re.sub(r"(quý\s+\S+|tháng\s+\S+|học kỳ\s+\S+)\s?/\s?(\d{4})(?!\d)", r"\1 năm \2", t, flags=re.I)
        t = re.sub(r"\s?/\s?(" + self.PER + r")(?![\wÀ-ỹ])", r" mỗi \1", t)
        def frac(m):
            a, b = int(m.group(1)), int(m.group(2))
            if a < b or b == 0 or b > 12 or a > 31:
                return f"{N.read_int(a, self.k)} phần {N.read_int(b, self.k)}"
            return f"{N.read_int(a, self.k)} tháng {N.month_name(b)}"
        t = re.sub(r"(?<![\w/.,])(\d{1,3})/(\d{1,3})(?![\w/])", frac, t)
        t = re.sub(r"(?<![\w\d])-\s?(?=\d)", "âm ", t)
        t = re.sub(r"(độ)\s?([CF])(?![\w])", lambda m: m.group(1) + (" xê" if m.group(2) == "C" else " ép"), t)
        t = re.sub(r"(?i)(mã số|số hiệu|mã|biển số|số tài khoản|số hợp đồng)\s+([\d][\d .-]{2,}\d)",
                   lambda m: f"{m.group(1)} {N.read_digits(re.sub(r'[^0-9]', '', m.group(2)))}", t)
        return t

    def _money(self, t: str) -> str:
        if self.re_money_before:
            def bef(m):
                big = (m.group(3) or "").strip()
                return f"{self.n(m.group(2))}{(' ' + big) if big else ''} {self.lex.money[m.group(1)]}"
            t = self.re_money_before.sub(bef, t)
        if self.re_money_after:
            t = self.re_money_after.sub(lambda m: f"{self.n(m.group(1))} {self.lex.money[m.group(2)]}", t)
        # "5 tỷ USD", "1,2 triệu đô"
        mk = [k for k in self.lex.money if k.isalpha() and len(k) >= 3]
        if mk:
            t = re.sub(r"(tỷ|tỉ|triệu|nghìn|ngàn)\s(" + "|".join(re.escape(k) for k in sorted(mk, key=len, reverse=True))
                       + r")(?![\w])", lambda m: f"{m.group(1)} {self.lex.money[m.group(2)]}", t)
        return t

    def _percent(self, t: str) -> str:
        return re.sub(r"(" + NUM + r")\s?%", lambda m: f"{self.n(m.group(1))} phần trăm", t)

    def _units(self, t: str) -> str:
        if not self.re_unit:
            return t
        return self.re_unit.sub(lambda m: f"{self.n(m.group(1))} {self.lex.units[m.group(2)]}", t)

    def _symbols(self, t: str) -> str:
        t = re.sub(r"(\d)\s?[x×]\s?(\d)", r"\1 nhân \2", t)
        t = re.sub(r"(?<![\w])~\s?(?=\d)", "khoảng ", t)
        t = re.sub(r"(?<![\w])>\s?(?=\d)", "hơn ", t)
        t = re.sub(r"(?<![\w])<\s?(?=\d)", "dưới ", t)
        t = re.sub(r"±\s?(?=\d)", "cộng trừ ", t)
        t = re.sub(r"(?<![\w])#\s?(?=\d)", "số ", t)
        t = re.sub(r"(\d)\s?\+\s?(\d)", r"\1 cộng \2", t)
        t = re.sub(r"(\d)\+(?![\d])", r"\1 trở lên", t)
        t = t.replace("&", " và ")
        t = re.sub(r"\s*[–—]\s*", ", ", t)
        t = t.replace("…", ", ").replace("...", ", ")
        t = re.sub(r"[“”\"«»]", "", t)
        t = re.sub(r"[()\[\]]", ", ", t)
        return t

    def _codes(self, t: str) -> str:
        """Mã chữ và số: F-35, A320, U23."""
        def rep(m):
            letters, num = m.group(1), m.group(2)
            return f"{spell(letters)} {N.read_int(int(num), self.k) if len(num) <= 4 else N.read_digits(num)}"
        return re.sub(r"(?<![\w])([A-Z]{1,3})-?(\d{1,6})(?![\w.,])", rep, t)

    def _caps(self, t: str) -> str:
        """Chữ viết tắt in hoa lạ: đánh vần (GDP -> gờ-đê-pê) nếu từ điển chưa có."""
        def rep(m):
            w = m.group(0)
            if re.search(r"[À-ỹ]", w.lower()) or len(w) > 6:
                return w
            return spell(w)
        return re.sub(r"(?<![\w])[A-ZĐ]{2,6}(?![\w])", rep, t)

    def _numbers(self, t: str) -> str:
        return re.sub(r"(?<![\w])" + NUM + r"(?![\w])", lambda m: self.n(m.group(0)), t)

    # ------------------------------------------------------------------ public
    def spoken(self, text: str) -> str:
        t = unicodedata.normalize("NFC", text or "")
        t = re.sub(r"https?://\S+", "", t)
        t = re.sub(r"\s+", " ", t).strip()
        t = self._phones(t)
        t = self._plates(t)
        t = self._dates(t)
        t = self._times(t)
        t = self._roman(t)
        t = re.sub(r"(?i)(mã số|số hiệu|biển số|số tài khoản|số hợp đồng|số hiệu chuyến bay)\s+(\d[\d .-]{2,}\d)",
                   lambda m: f"{m.group(1)} {N.read_digits(re.sub(r'[^0-9]', '', m.group(2)))}", t)
        t = self._ranges(t)
        t = self._percent(t)
        t = self._money(t)
        t = self._units(t)
        t = self._slashes(t)
        t = self._ordinals(t)
        t = self.lex.replace_words(t)
        t = self._codes(t)
        t = self._caps(t)
        t = self._symbols(t)
        t = self._numbers(t)
        t = re.sub(r"\b(khoảng|hơn|dưới)\s+\1\b", r"\1", t)
        t = re.sub(r"\s*,\s*(,\s*)+", ", ", t)
        t = re.sub(r"\s+([,.;:!?])", r"\1", t)
        t = re.sub(r"\s+", " ", t).strip(" ,")
        return t



def spoken(text: str, user_dict: dict | None = None, thousand: str = "nghìn") -> str:
    return Normalizer(user_dict, thousand).spoken(text)
