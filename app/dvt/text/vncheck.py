"""Tìm những chữ không phải âm tiết tiếng Việt trong lời đọc (tô vàng để anh sửa)."""
from __future__ import annotations

import re
import unicodedata

ONSETS = ["ngh", "ng", "gh", "gi", "kh", "nh", "ph", "qu", "th", "tr", "ch", "b", "c", "d", "đ", "g", "h", "k",
          "l", "m", "n", "p", "r", "s", "t", "v", "x", ""]
CODAS = ["ch", "ng", "nh", "c", "m", "n", "p", "t", ""]
# nguyên âm (đã bỏ dấu thanh)
NUCLEI = {
    "a", "ă", "â", "e", "ê", "i", "o", "ô", "ơ", "u", "ư", "y",
    "ai", "ao", "au", "ay", "âu", "ây", "eo", "êu", "ia", "iê", "iu", "oa", "oă", "oe", "oi", "ôi", "ơi", "ua",
    "uâ", "uê", "ui", "uô", "uơ", "uy", "ưa", "ưi", "ươ", "ưu", "yê", "oai", "oay", "oao", "oeo", "uây", "uôi",
    "ươi", "ươu", "uya", "uyê", "uyu", "yêu", "iêu", "ưu", "uê", "ue", "ưo", "uo",
}
TONES = str.maketrans({
    **{c: "a" for c in "àáảãạ"}, **{c: "ă" for c in "ằắẳẵặ"}, **{c: "â" for c in "ầấẩẫậ"},
    **{c: "e" for c in "èéẻẽẹ"}, **{c: "ê" for c in "ềếểễệ"}, **{c: "i" for c in "ìíỉĩị"},
    **{c: "o" for c in "òóỏõọ"}, **{c: "ô" for c in "ồốổỗộ"}, **{c: "ơ" for c in "ờớởỡợ"},
    **{c: "u" for c in "ùúủũụ"}, **{c: "ư" for c in "ừứửữự"}, **{c: "y" for c in "ỳýỷỹỵ"},
})
VOWELS = "aăâeêioôơuưy"


def is_vietnamese_syllable(word: str) -> bool:
    w = unicodedata.normalize("NFC", word.lower()).translate(TONES)
    if not w or not w.isalpha():
        return False
    for on in ONSETS:
        if not w.startswith(on):
            continue
        rest = w[len(on):]
        if on == "gi" and (not rest or rest[0] not in VOWELS):
            rest = "i" + rest
        if on == "qu" and rest and rest[0] not in VOWELS:
            continue
        for co in CODAS:
            if co and not rest.endswith(co):
                continue
            nuc = rest[:len(rest) - len(co)] if co else rest
            if nuc in NUCLEI:
                if on in ("k", "gh", "ngh") and nuc[0] not in "eêiy":
                    continue
                return True
    return False


def foreign_words(text: str) -> list[str]:
    """Các chữ trong lời đọc mà giọng Việt có thể đọc sai (tiếng nước ngoài, chữ viết tắt sót)."""
    out = []
    for w in re.findall(r"[A-Za-zÀ-ỹĐđ]+", text or ""):
        if not is_vietnamese_syllable(w):
            out.append(w)
    return out


def spans(text: str) -> list[tuple[int, int]]:
    """Vị trí các chữ lạ (để tô vàng trong ô soạn)."""
    out = []
    for m in re.finditer(r"[A-Za-zÀ-ỹĐđ]+", text or ""):
        if not is_vietnamese_syllable(m.group(0)):
            out.append((m.start(), m.end()))
    for m in re.finditer(r"\d", text or ""):
        out.append((m.start(), m.end()))
    return out
