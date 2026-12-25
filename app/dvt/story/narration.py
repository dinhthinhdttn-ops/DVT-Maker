"""Lời bình có sẵn: tách phần, đoạn, câu bằng quy tắc (không nhờ AI), giữ nguyên từng chữ; gợi ý chia cảnh,
bố cục và khối số liệu. AI (nếu có) chỉ trả số thứ tự câu và gợi ý, không trả lại lời văn, nên không thể đổi
chữ của anh."""
from __future__ import annotations

import json
import re
import unicodedata

ROMAN = r"(?:[IVXLC]+)"
HEAD_RE = re.compile(rf"^\s*(?:(PHẦN|Phần|CHƯƠNG|Chương|MỤC|Mục)\s+({ROMAN}|\d+)\s*[.:\-–—]?\s*(.*)|({ROMAN})\s*[.\-–—]\s+(.+))$")
ABBR = {"tp", "th.s", "ths", "ts", "pgs", "gs", "bs", "ks", "đ/c", "v.v", "tt", "q", "p", "st", "no", "mr", "mrs",
        "ubnd", "hđnd", "tw", "ttg", "nđ-cp", "qđ", "tr", "vd"}


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


def _is_caps(s: str) -> bool:
    letters = [c for c in s if c.isalpha()]
    return len(letters) >= 4 and sum(c.isupper() for c in letters) / len(letters) > 0.8


def heading(line: str):
    """Dòng tiêu đề phần: trả (số phần hoặc '', tên phần) hoặc None."""
    s = line.strip()
    if not s or len(s) > 140:
        return None
    m = HEAD_RE.match(s)
    if m:
        if m.group(1):
            return (m.group(2), (m.group(3) or "").strip())
        return (m.group(4), m.group(5).strip())
    if _is_caps(s) and not s.endswith((".", "!", "?", ",", ";")) and len(s.split()) <= 16:
        return ("", s)
    return None


def split_sentences(text: str) -> list[str]:
    """Tách câu, giữ nguyên chữ. Không tách ở số (1.500, 3.5), chữ viết tắt (TP., ThS.), dấu chấm trong ngoặc."""
    text = re.sub(r"\s+", " ", nfc(text)).strip()
    if not text:
        return []
    out, start, i, n = [], 0, 0, len(text)
    while i < n:
        c = text[i]
        if c in ".!?…":
            j = i + 1
            while j < n and text[j] in ".!?…\"”’)»":
                j += 1
            if j >= n:
                break
            if text[j] != " ":
                i = j
                continue
            k = j + 1
            nxt = text[k] if k < n else ""
            prev_word = re.findall(r"([\wĐđ./-]+)$", text[start:i])
            pw = (prev_word[0] if prev_word else "").lower().rstrip(".")
            if c == "." and (pw in ABBR or (len(pw) == 1 and pw.isalpha())):
                i = j
                continue
            if nxt and (nxt.isupper() or nxt.isdigit() or nxt in "\"“‘(«-–"):
                out.append(text[start:j].strip())
                start = j + 1
            i = j
            continue
        i += 1
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return [s for s in out if s]


def parse(text: str) -> dict:
    """Văn bản -> {"title": str, "parts": [{"no", "name", "head", "paras": [[câu, ...], ...]}]}.
    Dòng tiêu đề đứng trước mọi phần là tên video. Đoạn cách nhau bằng dòng trống (hoặc xuống dòng)."""
    text = nfc(text).replace("\r\n", "\n").replace("\r", "\n")
    blocks, cur = [], []
    for ln in text.split("\n"):
        if not ln.strip():
            if cur:
                blocks.append(cur)
                cur = []
            continue
        h = heading(ln)
        if h is not None:
            if cur:
                blocks.append(cur)
                cur = []
            blocks.append(("H", ln.strip(), h))
            continue
        cur.append(ln.strip())
    if cur:
        blocks.append(cur)
    title, parts = "", []
    for b in blocks:
        if isinstance(b, tuple):
            no, name = b[2]
            if not parts and not title and not no:
                title = b[1]
                continue
            parts.append({"no": no, "name": name or b[1], "head": b[1], "paras": []})
            continue
        if not parts:
            parts.append({"no": "", "name": "", "head": "", "paras": []})
        para = split_sentences(" ".join(b))
        if para:
            parts[-1]["paras"].append(para)
    return {"title": title, "parts": [p for p in parts if p["paras"] or p["head"]]}


# ------------------------------------------------------------------ số liệu trong câu
UNIT_STOP = {"và", "với", "cho", "của", "được", "trong", "tại", "là", "đã", "để", "từ", "đến", "trên", "dưới", "khi",
             "thì", "mà", "nhưng", "hoặc", "các", "những", "này", "đó", "có", "gồm", "vào", "theo", "về", "người"}
NUM_RE = re.compile(r"(?<![\w/])(?:trên|gần|hơn|khoảng)?\s*\d[\d.,]*(?:/\d[\d.,]*)?\s*%?")


UNITS = sorted([
    "tỷ đồng", "triệu đồng", "nghìn đồng", "ngàn đồng", "đồng", "km", "m", "m2", "m²", "ha", "tấn", "kg", "%",
    "lượt cử tri", "lượt", "cử tri", "hộ nghèo", "hộ", "suất quà", "suất", "xe đạp", "hội nghị", "ý kiến",
    "khu dân cư", "xóm", "thôn", "bản", "đợt ra quân", "đợt", "học sinh", "người", "hội viên", "đoàn viên", "tuyến",
    "Ban", "dự thảo", "công trình", "căn nhà", "nhà", "lớp", "buổi", "chi hội", "tổ", "cuộc", "lần", "năm", "tháng",
    "ngày", "giờ", "phút", "đơn vị", "doanh nghiệp", "sản phẩm", "đầu mối", "mô hình", "câu lạc bộ", "gia đình",
    "trường", "tổ chức", "văn bản", "nghị quyết", "kiến nghị", "phần quà", "chiếc", "cái", "con", "cây", "điểm",
], key=lambda x: -len(x))


def numbers_in(sentence: str) -> list[dict]:
    """Các con số trong câu: value (đúng như trong câu, kèm đơn vị), label (cụm từ đi sau), pos (tỉ lệ vị trí)."""
    s = nfc(sentence)
    out = []
    for m in re.finditer(r"\d[\d.,]*(?:/\d[\d.,]*)?\s*%?", s):
        raw = m.group().rstrip()
        while raw and raw[-1] in ".,":
            raw = raw[:-1]
        a = m.start()
        b = a + len(raw)
        if re.fullmatch(r"(19|20)\d\d", raw):
            pre = s[max(0, a - 6):a].lower()
            if "năm" in pre or "khóa" in pre or a == 0:
                continue            # năm, không phải con số cần nhớ
        rest = s[b:]
        low = rest.lower()
        unit = ""
        for u in UNITS:
            if low.startswith(" " + u.lower()) and (len(low) == len(u) + 1 or not low[len(u) + 1].isalnum()):
                unit = rest[1:len(u) + 1]
                break
        if not unit and "%" not in raw:
            ws = re.findall(r"\S+", rest)[:2]
            got = []
            for w in ws:
                core = w.strip(",.;:()“”\"")
                if not core or core.lower() in UNIT_STOP or core[0].isdigit():
                    break
                got.append(core)
                if w[-1:] in ",.;:":
                    break
            unit = " ".join(got)
        value = (raw + (" " + unit if unit else "")).strip()
        if not unit and "%" not in raw:
            n = int(re.sub(r"\D", "", raw.split("/")[0]) or 0)
            if n < 2:
                continue
        after = rest[1 + len(unit):] if unit else rest
        lab = re.split(r"[,;:]|\.\s|\.$| và (?=\d)| với (?=\d)", after.strip(), maxsplit=1)[0].strip()
        lab_words = [w for w in lab.split()[:7]]
        while lab_words and lab_words[0].lower() in ("và", "với", "được", "đã", "là"):
            lab_words = lab_words[1:]
        if any(ch.isdigit() for ch in " ".join(lab_words[:1])):
            lab_words = []
        label = " ".join(lab_words).rstrip(".!")
        if not label:
            before = re.split(r"[,.;:]", s[:a])[-1].strip().split()[-6:]
            while before and before[-1].lower() in UNIT_STOP:
                before = before[:-1]
            label = " ".join(before)
        if s.find(value) < 0:
            value = raw
        if out and value in out[-1]["label"]:
            pl = out[-1]["label"]
            head = pl[:pl.find(value)].strip()
            if re.search(r"(trị giá|tương đương|gồm|tổng|tức|bằng)\s*$", head.lower()):
                continue             # "101 suất quà trị giá 72.700.000 đồng": số sau là một phần nhãn số trước
            out[-1]["label"] = head.rstrip(" ,;") if head and head.lower() not in ("lên", "xuống", "còn", "đến", "tới")\
                else " ".join(re.split(r"[,.;:]", s[:int(out[-1]["pos"] * len(s))])[-1].split()[-6:])
        out.append({"value": value, "label": label, "pos": round(a / max(1, len(s)), 3)})
    return out


def list_items(sentence: str) -> list[str]:
    """Câu liệt kê ("gồm: a; b; c" hoặc "a, b, c và d" sau dấu hai chấm): các mục, giữ nguyên chữ."""
    s = nfc(sentence).rstrip(".")
    if ":" not in s:
        return []
    tail = s.split(":", 1)[1]
    sep = r";" if ";" in tail else r", và |,(?=\s)"
    parts = [p.strip() for p in re.split(sep, tail) if p.strip()]
    parts = [re.sub(r"^và\s+", "", p) for p in parts]
    return parts if 3 <= len(parts) <= 8 and all(len(p) < 90 for p in parts) else []


# ------------------------------------------------------------------ dựng cảnh bằng quy tắc
def _year_label(s_: dict, x: dict) -> str:
    """Nhãn cho cột biểu đồ: năm gần nhất đứng trước con số trong câu, không có thì nhãn thường."""
    txt = s_["display"]
    a = int(x["pos"] * len(txt))
    ys = [m for m in re.finditer(r"(?:năm|Năm)\s+((?:19|20)\d\d)", txt) if m.start() < a]
    return ys[-1].group(1) if ys else x["label"]


def _same_unit(nums) -> bool:
    units = [re.sub(r"^[\d.,/%\s]+", "", x["value"]).strip().lower() for _, x in nums]
    return len(set(units)) == 1 and all(re.search(r"\d", x["value"]) for _, x in nums)


def roman_to_int(s: str) -> int:
    vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
    tot, prev = 0, 0
    for c in reversed(s.upper()):
        v = vals.get(c, 0)
        tot += -v if v < prev else v
        prev = max(prev, v)
    return tot


def _sentence(sid: int, text: str) -> dict:
    return {"id": f"s{sid}", "display": text, "spoken": text, "sources": [], "keywords": [], "locked": True}


def build_scenes(doc: dict, kind: dict, read_headings: bool = True) -> tuple[list[dict], str]:
    """Chia cảnh bằng quy tắc: bìa đầu video, bìa mỗi phần, cảnh 1-3 câu, câu nhiều số thành khối số liệu,
    câu liệt kê thành danh sách, đổi bố cục để hai cảnh liền nhau không giống nhau; câu cảm ơn cuối thành màn kết."""
    scenes, n = [], [0]
    label = kind.get("part_label", "PHẦN")

    def sent(text):
        n[0] += 1
        return _sentence(n[0], text)

    title = doc.get("title") or ""
    if title:
        scenes.append({"id": "bia0", "layout": "bia", "part": 0, "title": "",
                       "say": [sent(title)] if read_headings else [],
                       "cover": {"mode": "mau", "kicker": "", "lines": [{"text": title, "role": "title"}]}})
    last_layout = "bia"
    rot_plain = ["anh_lon", "tran", "anh_lon", "cuon"]
    plain_i = 0
    for pi, part in enumerate(doc.get("parts") or []):
        pno = pi + 1
        no = part.get("no") or ""
        part_label = ""
        if no:
            num = roman_to_int(no) if re.fullmatch(ROMAN, no) else int(no) if no.isdigit() else pno
            part_label = f"{label} {num}".strip() if label else ""
        name = (part.get("name") or "").strip()
        if part.get("head"):
            scenes.append({"id": f"bia{pno}", "layout": "bia", "part": pno, "part_label": part_label,
                           "title": "", "say": [sent(part["head"])] if read_headings else [],
                           "cover": {"mode": "mau", "kicker": part_label,
                                     "lines": [{"text": name or part["head"], "role": "title"}]}})
            last_layout = "bia"
        for para in part["paras"]:
            groups, cur = [], []
            chart = "bieu_do_cot" in (kind.get("blocks") or [])
            for si, s in enumerate(para):
                cur.append(s)
                nums = sum(len(numbers_in(x)) for x in cur)
                if len(cur) >= 2 and (nums >= 2 or len(cur) >= 3 or sum(len(x) for x in cur) > 260):
                    nxt = para[si + 1] if si + 1 < len(para) else ""
                    if chart and nxt and len(cur) < 4 and numbers_in(nxt) and \
                            _same_unit([(None, x) for y in cur + [nxt] for x in numbers_in(y)]):
                        continue      # chuỗi số cùng đơn vị (qua các năm): giữ chung một cảnh để vẽ biểu đồ
                    groups.append(cur)
                    cur = []
            if cur:
                if groups and len(cur) == 1 and len(groups[-1]) < 3 and len(cur[0]) < 120 and \
                        not list_items(cur[0]) and not (numbers_in(cur[0]) and
                                                        any(numbers_in(x) for x in groups[-1])):
                    groups[-1] += cur
                else:
                    groups.append(cur)
            for g in groups:
                say = [sent(x) for x in g]
                sc = {"id": f"c{len(scenes)}", "part": pno, "part_label": part_label, "title": (name or "").upper(),
                      "say": say, "shots": [], "blocks": []}
                lst = next(((s_, list_items(s_["display"])) for s_ in say if list_items(s_["display"])), None)
                nums = [(s_, x) for s_ in say for x in numbers_in(s_["display"])]
                if lst:
                    sc["layout"] = "anh_khoi"
                    s_, items = lst
                    k = len(items)
                    kb = kind.get("blocks") or []
                    lt = next((x for x in kb if x in ("quy_trinh", "danh_sach", "dong_thoi_gian")), "danh_sach")
                    lt = "danh_sach" if lt == "dong_thoi_gian" else lt
                    if lt == "quy_trinh" and k > 6:
                        lt = "danh_sach"
                    sc["blocks"] = [{"type": lt, "items": [
                        {"text": it, "at": [s_["id"], round(0.25 + 0.7 * j / max(1, k), 3)], "from": s_["id"]}
                        for j, it in enumerate(items)]}]
                elif len(nums) >= 3 and "bieu_do_cot" in (kind.get("blocks") or []) and _same_unit(nums):
                    sc["layout"] = "khoi"           # cùng một đơn vị (hộ, tấn, %): so trên biểu đồ cột
                    sc["blocks"] = [{"type": "bieu_do_cot", "items": [
                        {"value": x["value"], "label": _year_label(s_, x), "at": [s_["id"], x["pos"]], "from": s_["id"]}
                        for s_, x in nums[:7]]}]
                elif len(nums) >= 3 and len(nums) <= 3 and last_layout != "ba_anh":
                    sc["layout"] = "ba_anh"
                    sc["blocks"] = [{"type": "so_lieu", "items": [
                        {"value": x["value"], "label": x["label"], "at": [s_["id"], x["pos"]], "from": s_["id"]}
                        for s_, x in nums]}]
                elif nums:
                    sc["layout"] = "anh_khoi"
                    sc["blocks"] = [{"type": "so_lieu", "items": [
                        {"value": x["value"], "label": x["label"], "at": [s_["id"], x["pos"]], "from": s_["id"]}
                        for s_, x in nums[:5]]}]
                else:
                    lay = rot_plain[plain_i % len(rot_plain)]
                    plain_i += 1
                    if lay == last_layout:
                        lay = rot_plain[plain_i % len(rot_plain)]
                        plain_i += 1
                    sc["layout"] = lay
                    if lay in ("anh_lon",):
                        sc["caption"] = ""
                if sc["layout"] == "anh_khoi" and last_layout == "anh_khoi":
                    prev = scenes[-1]
                    sc["side"] = "phai" if prev.get("side", "trai") == "trai" else "trai"
                last_layout = sc["layout"]
                scenes.append(sc)
    # câu cuối là lời cảm ơn hoặc khẩu hiệu: thành màn kết
    if scenes and scenes[-1].get("layout") not in ("bia",):
        lastsc = scenes[-1]
        tail = lastsc["say"][-1]["display"] if lastsc["say"] else ""
        if re.search(r"(cảm ơn|trân trọng|chúc|!$)", tail.lower()):
            if len(lastsc["say"]) > 1:
                moved = lastsc["say"].pop()
                say = [moved]
            else:
                say = scenes.pop()["say"]
            scenes.append({"id": "ket", "layout": "ket", "part": (scenes[-1].get("part") if scenes else 0),
                           "title": "", "say": say,
                           "cover": {"mode": "mau", "lines": [{"text": say[0]["display"], "role": "title",
                                                               "size": 0.06}]}})
    for i, sc in enumerate(scenes):
        sc.setdefault("id", f"c{i}")
        sc.setdefault("shots", [])
        sc.setdefault("blocks", [])
    return scenes, title


def all_sentences(scenes: list[dict]) -> list[dict]:
    return [s for sc in scenes for s in sc.get("say") or []]


# ------------------------------------------------------------------ AI gợi ý chia cảnh (chỉ số thứ tự)
AI_SCHEMA = {"type": "object", "properties": {"scenes": {"type": "array", "items": {
    "type": "object", "properties": {
        "sentences": {"type": "array", "items": {"type": "integer"}},
        "layout": {"type": "string"}, "title": {"type": "string"}, "caption": {"type": "string"},
        "block": {"type": "string"},
        "items": {"type": "array", "items": {"type": "object", "properties": {
            "sentence": {"type": "integer"}, "value": {"type": "string"}, "label": {"type": "string"}},
            "required": ["sentence", "value"]}}},
    "required": ["sentences", "layout"]}}}, "required": ["scenes"]}


def ai_prompt(scenes: list[dict], kind: dict, layouts: list[str], blocks: list[str]) -> str:
    lines = []
    k = 0
    for sc in scenes:
        for s in sc.get("say") or []:
            k += 1
            tag = " [BÌA]" if sc.get("layout") in ("bia", "ket") else ""
            lines.append(f"{k}.{tag} {s['display']}")
    return (
        f"Đây là lời bình của một video loại '{kind['label']}'. Các câu đã đánh số. Hãy chia các câu thành cảnh "
        f"theo đúng thứ tự (mỗi câu thuộc đúng một cảnh, cảnh 1-3 câu, câu [BÌA] đứng riêng một cảnh với "
        f"layout 'bia'), chọn bố cục trong {layouts}, khối số liệu trong {blocks} nếu cảnh có số, "
        "title là tên ngắn của ý (viết hoa, tối đa 8 chữ), caption là dải tên dưới ảnh (tối đa 10 chữ, có thể trống). "
        "Với khối số liệu, items chỉ ghi số thứ tự câu chứa con số và chép NGUYÊN VĂN con số kèm đơn vị như trong "
        "câu (value), label là vài chữ giải thích lấy từ câu. TUYỆT ĐỐI không viết lại hay sửa lời bình, không "
        "tự nghĩ ra số. Không để hai cảnh liền nhau cùng bố cục trừ khi đang nói tiếp một ý.\n\n" + "\n".join(lines))


def apply_ai(scenes: list[dict], ans: dict, layouts: list[str], blocks: list[str]) -> list[dict] | None:
    """Dựng lại cảnh theo gợi ý của AI. Kiểm: phủ đủ mọi câu đúng thứ tự, bìa giữ nguyên, số có trong câu.
    Sai bất kỳ điều gì thì trả None (dùng cách chia bằng quy tắc)."""
    flat, cover_of = [], {}
    for sc in scenes:
        for s in sc.get("say") or []:
            flat.append(s)
            if sc.get("layout") in ("bia", "ket"):
                cover_of[len(flat)] = sc
    try:
        seq = [i for x in ans["scenes"] for i in x["sentences"]]
    except (KeyError, TypeError):
        return None
    if seq != list(range(1, len(flat) + 1)):
        return None
    out, used_cover = [], set()
    for k, x in enumerate(ans["scenes"]):
        idx = x["sentences"]
        if any(i in cover_of for i in idx):
            if len(idx) != 1:
                return None
            c = cover_of[idx[0]]
            out.append(json.loads(json.dumps(c, ensure_ascii=False)))
            used_cover.add(id(c))
            continue
        say = [flat[i - 1] for i in idx]
        lay = x.get("layout") if x.get("layout") in layouts and x.get("layout") not in ("bia", "ket") else "anh_lon"
        sc = {"id": f"c{k}", "layout": lay, "title": (x.get("title") or "").strip()[:80],
              "caption": (x.get("caption") or "").strip()[:90], "say": say, "shots": [], "blocks": []}
        prev = next((s for s in reversed(scenes) if any(z["id"] == say[0]["id"] for z in s.get("say") or [])), None)
        if prev:
            sc["part"], sc["part_label"] = prev.get("part"), prev.get("part_label", "")
        bt = x.get("block") if x.get("block") in blocks else ("so_lieu" if x.get("items") else "")
        items = []
        for it in x.get("items") or []:
            i = it.get("sentence")
            if not isinstance(i, int) or not (1 <= i <= len(flat)) or i not in idx:
                continue
            s = flat[i - 1]
            v = (it.get("value") or "").strip()
            if not v or not value_in(v, s["display"]):
                continue         # số không có trong câu: bỏ, không để AI tự nghĩ ra số
            pos = s["display"].find(v.split()[0]) / max(1, len(s["display"]))
            items.append({"value": v, "label": (it.get("label") or "").strip()[:80], "at": [s["id"], round(pos, 3)],
                          "from": s["id"]})
        if bt and items:
            if bt == "danh_sach":
                sc["blocks"] = [{"type": "danh_sach", "items": [{"text": z["value"] + (" " + z["label"] if z["label"]
                                                                                        else ""), "at": z["at"],
                                                                 "from": z["from"]} for z in items]}]
            elif bt in ("bieu_do_cot", "bieu_do_duong", "bieu_do_tron", "xep_hang", "pheu", "cham_diem"):
                sc["blocks"] = [{"type": bt, "items": items[:8]}]
            elif bt == "dong_thoi_gian":
                sc["blocks"] = [{"type": bt, "items": [{"label": z["value"], "text": z["label"], "at": z["at"],
                                                        "from": z["from"]} for z in items[:6]]}]
            elif bt in ("quy_trinh", "nhan_qua", "uu_nhuoc"):
                sc["blocks"] = [{"type": bt, "items": [{"text": (z["value"] + " " + z["label"]).strip(), "at": z["at"],
                                                        "from": z["from"]} for z in items[:6]]}]
            elif bt == "so_sanh" and len(items) >= 2:
                sc["blocks"] = [{"type": bt, "items": [{"title": z["label"], "value": z["value"], "at": z["at"],
                                                        "from": z["from"]} for z in items[:2]]}]
            else:
                sc["blocks"] = [{"type": "so_lieu", "items": items[:6]}]
        elif lay in ("anh_khoi", "ba_anh", "ba_anh_doc", "khoi"):
            sc["layout"] = "anh_lon"
        out.append(sc)
    return out


# ------------------------------------------------------------------ kiểm số
def _digits(s: str) -> list[str]:
    return [re.sub(r"[.,]", "", x) for x in re.findall(r"\d[\d.,]*", s or "")]


def value_in(value: str, sentence: str) -> bool:
    """Mọi số trong value có mặt trong câu (so sau khi bỏ dấu chấm, phẩy ngăn cách)."""
    ds = _digits(value)
    if not ds:
        return nfc(value).lower() in nfc(sentence).lower()
    have = set(_digits(sentence))
    if all(d in have for d in ds):
        return True
    try:                         # số viết bằng chữ trong câu: đổi số thành chữ rồi so
        from ..text import numbers as NB
        low = nfc(sentence).lower()
        return all(NB.read_int(int(d)) in low for d in ds)
    except Exception:  # noqa: BLE001
        return False


def check_numbers(scenes: list[dict], sources: list[dict] | None = None) -> list[dict]:
    """Mọi value trong khối phải có trong câu hoặc nguồn mà 'from' trỏ tới. Trả danh sách lỗi."""
    sent = {s["id"]: s["display"] for sc in scenes for s in sc.get("say") or []}
    src = {s.get("id"): (s.get("text") or "") for s in sources or []}
    bad = []
    for i, sc in enumerate(scenes):
        for b in sc.get("blocks") or []:
            for key in ("items", "rows"):
                for it in b.get(key) or []:
                    vals = [it.get("value", "")] if key == "items" else [str(c) for c in (it.get("cells") or [])[1:]]
                    if b.get("type") in ("danh_sach",):
                        continue
                    fr = it.get("from")
                    for v in vals:
                        if not _digits(v):
                            continue
                        if not fr:
                            bad.append({"scene": i, "value": v, "why": "chưa ghi câu hoặc nguồn chứa con số"})
                        elif not value_in(v, sent.get(fr) or src.get(fr) or ""):
                            bad.append({"scene": i, "value": v, "why": "con số không có trong câu hoặc nguồn"})
    return bad
