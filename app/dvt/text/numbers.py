"""Đọc số bằng chữ tiếng Việt: số nguyên, số thập phân, số La Mã, đọc từng chữ số."""
from __future__ import annotations

DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
UNITS = ["", "nghìn", "triệu", "tỷ"]


def _three(n: int, full: bool) -> str:
    """Đọc 0..999. full=True: nhóm không đứng đầu nên đọc đủ 'không trăm', 'linh'."""
    tram, rest = divmod(n, 100)
    chuc, dv = divmod(rest, 10)
    out: list[str] = []
    if tram or full:
        out += [DIGITS[tram], "trăm"]
    if chuc == 0:
        if dv:
            if tram or full:
                out.append("linh")
            out.append(DIGITS[dv])
        return " ".join(out)
    if chuc == 1:
        out.append("mười")
    else:
        out += [DIGITS[chuc], "mươi"]
    if dv == 1:
        out.append("mốt" if chuc > 1 else "một")
    elif dv == 4:
        out.append("tư" if chuc > 1 else "bốn")
    elif dv == 5:
        out.append("lăm")
    elif dv:
        out.append(DIGITS[dv])
    return " ".join(out)


def read_int(n: int, thousand: str = "nghìn") -> str:
    if n < 0:
        return "âm " + read_int(-n, thousand)
    if n == 0:
        return "không"
    if n >= 10 ** 18:
        return read_digits(str(n))
    units = ["", thousand, "triệu", "tỷ", thousand + " tỷ", "triệu tỷ"]
    groups = []
    while n:
        n, g = divmod(n, 1000)
        groups.append(g)
    out = []
    top = len(groups) - 1
    for i in range(top, -1, -1):
        g = groups[i]
        if g == 0:
            # giữ chữ "tỷ" khi cả nhóm tỷ bằng 0 nhưng còn nhóm lớn hơn (vd 1 nghìn tỷ)
            continue
        out.append(_three(g, full=i < top))
        if units[i]:
            out.append(units[i])
    return " ".join(out).strip()


def read_digits(s: str) -> str:
    return " ".join(DIGITS[int(c)] for c in s if c.isdigit())


def read_decimal(int_part: str, frac: str, thousand: str = "nghìn") -> str:
    """'3', '05' -> 'ba phẩy không năm'; '12', '5' -> 'mười hai phẩy năm'."""
    left = read_int(int(int_part or "0"), thousand)
    frac = frac.rstrip()
    if not frac:
        return left
    if len(frac) <= 2 and not frac.startswith("0"):
        right = read_int(int(frac), thousand)
    else:
        right = read_digits(frac)
    return f"{left} phẩy {right}"


ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def roman_to_int(s: str) -> int | None:
    s = s.upper()
    if not s or any(c not in ROMAN for c in s):
        return None
    total, prev = 0, 0
    for c in reversed(s):
        v = ROMAN[c]
        total = total - v if v < prev else total + v
        prev = max(prev, v)
    # chỉ nhận cách viết chuẩn
    return total if int_to_roman(total) == s else None


def int_to_roman(n: int) -> str:
    vals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
            (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    out = ""
    for v, r in vals:
        while n >= v:
            out += r
            n -= v
    return out


def ordinal(n: int, thousand: str = "nghìn") -> str:
    """'thứ 1' -> 'thứ nhất', 'thứ 4' -> 'thứ tư'."""
    return {1: "nhất", 4: "tư"}.get(n, read_int(n, thousand))


def month_name(m: int) -> str:
    return {4: "tư"}.get(m, read_int(m))
