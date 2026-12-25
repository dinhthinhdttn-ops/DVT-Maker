"""Ghép ảnh, video với câu.

Bước 2, AI mô tả từng ảnh nhỏ (khoảng 12 ảnh mỗi lượt): nội dung, nơi chốn, số người, chữ đọc được trên phông và
băng rôn, vị trí mặt người, chất lượng. Bước 3, AI chỉ nhận chữ (câu và mô tả), chọn ảnh cho từng cảnh. Sau đó mã
kiểm và ép luật cứng: không dùng lại ảnh, mỗi ảnh hiện tối thiểu khoảng 2,5 giây, chữ trên phông trái với lời đọc
thì loại, không cắt mất đầu người, ảnh gần nghĩa thì đánh dấu cho anh biết. Không có AI thì ghép theo tên thư mục,
tên tệp và thứ tự."""
from __future__ import annotations

import base64
import json
import re
import unicodedata

from . import media_assets as MA

SLOTS = {"ba_anh": 3, "ba_anh_doc": 3}
NO_SHOTS = {"khoi", "ket"}


def toks(s: str) -> set:
    s = unicodedata.normalize("NFD", (s or "").lower()).replace("đ", "d")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    stop = {"va", "cua", "cac", "nhung", "cho", "duoc", "trong", "tai", "la", "da", "de", "voi", "nam", "mot",
            "co", "khong", "nay", "do", "tu", "den", "theo", "ve", "img", "dsc", "jpg", "png", "mp4", "anh"}
    return {w for w in re.findall(r"[a-z0-9]+", s) if len(w) > 1 and w not in stop and not w.isdigit()}


def years(s: str) -> set:
    return set(re.findall(r"\b(19\d\d|20\d\d)\b", s or ""))


def ordinals(s: str) -> set:
    return set(re.findall(r"(?:kỳ họp|lần|khóa)\s+(thứ\s+\w+|[IVXL]+|\d+)", (s or "").lower()))


def scene_text(sc) -> str:
    return " ".join([sc.get("title", ""), sc.get("caption", "")] + [s["display"] for s in sc.get("say") or []])


def item_text(it) -> str:
    d = it.get("desc") or {}
    return " ".join([it.get("folder", ""), it.get("name", ""), d.get("noi_dung", ""), d.get("noi_chon", ""),
                     d.get("chu", "")])


def est_dur(sc) -> float:
    w = sum(len(s["display"].split()) for s in sc.get("say") or [])
    return max(2.5, w / 2.8 + 0.4 * len(sc.get("say") or []))


def slots_for(sc, dur) -> int:
    lay = sc.get("layout", "anh_lon")
    if lay in NO_SHOTS:
        return 0
    if lay == "bia":
        return 0
    if lay in SLOTS:
        return SLOTS[lay]
    return max(1, min(4, int(dur // 3.6)))


def conflict(it, sc) -> str:
    """Chữ trên ảnh trái với lời đọc: khác năm, khác kỳ họp."""
    d = it.get("desc") or {}
    txt = d.get("chu", "") + " " + it.get("folder", "") + " " + it.get("name", "")
    st = scene_text(sc)
    y1, y2 = years(txt), years(st)
    if y1 and y2 and not (y1 & y2):
        return f"chữ trên ảnh ghi năm {', '.join(sorted(y1))}, lời đọc nói năm {', '.join(sorted(y2))}"
    o1, o2 = ordinals(d.get("chu", "")), ordinals(st)
    if o1 and o2 and not (o1 & o2):
        return "chữ trên ảnh ghi khác kỳ họp hoặc khác lần với lời đọc"
    return ""


def focus_of(it) -> list:
    """Điểm giữ khi cắt ảnh: trên các khuôn mặt một chút (không cắt mất đầu); không có thì 0,5 / 0,42."""
    faces = (it.get("desc") or {}).get("mat") or []
    try:
        if faces:
            xs = [f[0] + f[2] / 2 for f in faces]
            ys = [f[1] for f in faces]
            return [round(sum(xs) / len(xs), 3), round(max(0.2, min(ys) + 0.08), 3)]
    except (TypeError, IndexError, KeyError):
        pass
    return [0.5, 0.42]


# ------------------------------------------------------------------ AI mô tả ảnh
DESC_SCHEMA = {"type": "array", "items": {"type": "object", "properties": {
    "id": {"type": "string"}, "noi_dung": {"type": "string"}, "noi_chon": {"type": "string"},
    "so_nguoi": {"type": "integer"}, "chu": {"type": "string"},
    "mat": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}},
    "chat_luong": {"type": "integer"}, "lam_nen": {"type": "boolean"}}, "required": ["id", "noi_dung"]}}

DESC_PROMPT = ("Mô tả từng ảnh dưới đây (ảnh có mã ghi ngay trước). Trả về mảng JSON, mỗi ảnh một mục: id, noi_dung "
               "(một câu tả việc đang diễn ra), noi_chon (nơi chốn nếu nhận ra), so_nguoi (ước lượng), chu (chép NGUYÊN "
               "VĂN chữ đọc được trên phông, băng rôn, biển; không có thì để trống), mat (vị trí các khuôn mặt, mỗi mặt "
               "[x, y, rộng, cao] theo tỉ lệ 0..1 của ảnh), chat_luong (1 rất kém tới 5 rất tốt), lam_nen (ảnh có hợp "
               "làm nền tràn màn hình không). Không đoán tên người.")


def describe(gem, model, items: list[dict], progress=None, cancelled=None, batch: int = 12) -> int:
    """Gửi ảnh nhỏ theo lô (mỗi lô dưới 10 MB), lưu mô tả vào tư liệu và bộ nhớ đệm chung."""
    todo = [it for it in items if not it.get("desc") and it.get("thumb")]
    cache = MA.load_desc_cache()
    done = 0
    for k in range(0, len(todo), batch):
        if cancelled and cancelled():
            break
        part = todo[k:k + batch]
        parts = [{"text": DESC_PROMPT}]
        for it in part:
            try:
                data = open(it["thumb"], "rb").read()
            except OSError:
                continue
            parts.append({"text": f"Ảnh {it['id']}:"})
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(data).decode()}})
        if progress:
            progress(k / max(1, len(todo)), f"AI xem ảnh {k + 1}-{min(len(todo), k + batch)}/{len(todo)}")
        ans = gem.generate(model, parts, schema=DESC_SCHEMA, temperature=0.2, max_tokens=8192)
        by = {str(x.get("id")): x for x in (ans or []) if isinstance(x, dict)}
        for it in part:
            d = by.get(it["id"])
            if d:
                d.pop("id", None)
                it["desc"] = d
                cache[it["id"]] = d
                done += 1
        MA.save_desc_cache(cache)
    return done


# ------------------------------------------------------------------ ghép
MATCH_SCHEMA = {"type": "object", "properties": {"scenes": {"type": "array", "items": {
    "type": "object", "properties": {
        "scene": {"type": "integer"},
        "picks": {"type": "array", "items": {"type": "object", "properties": {
            "image": {"type": "string"}, "sentence": {"type": "integer"}, "why": {"type": "string"},
            "score": {"type": "number"}}, "required": ["image"]}}},
    "required": ["scene", "picks"]}}}, "required": ["scenes"]}


def ai_match(gem, model, scenes: list[dict], items: list[dict]) -> dict:
    """AI chọn ảnh cho từng cảnh chỉ từ chữ (câu và mô tả). Trả {cảnh: [(mã ảnh, câu thứ mấy, lý do, điểm)]}."""
    code = {it["id"]: f"A{k + 1}" for k, it in enumerate(items)}
    back = {v: k for k, v in code.items()}
    lines = ["TƯ LIỆU:"]
    for it in items:
        d = it.get("desc") or {}
        lines.append(f"{code[it['id']]} [{it['type']}] thư mục '{it.get('folder', '')}', tệp '{it.get('name', '')}'"
                     + (f": {d.get('noi_dung', '')}" if d else "") + (f" | chữ: {d['chu']}" if d.get("chu") else ""))
    lines.append("\nCẢNH:")
    for i, sc in enumerate(scenes):
        n = slots_for(sc, est_dur(sc))
        if not n:
            continue
        say = " / ".join(f"({k + 1}) {s['display']}" for k, s in enumerate(sc.get("say") or []))
        lines.append(f"Cảnh {i} (cần {n} ảnh) {sc.get('title', '')}: {say}")
    prompt = ("Chọn tư liệu cho từng cảnh của video, đúng nội dung câu đọc. Mỗi tư liệu chỉ dùng một lần. Ảnh có chữ "
              "trên phông trái với lời đọc (khác năm, khác kỳ họp, khác tên hội nghị) thì không chọn. Với mỗi ảnh "
              "ghi câu thứ mấy (sentence, bắt đầu từ 1) thì ảnh hiện, lý do ngắn và điểm chắc chắn 0..1.\n\n"
              + "\n".join(lines))
    ans = gem.generate(model, [{"text": prompt}], schema=MATCH_SCHEMA, temperature=0.2, max_tokens=16384)
    out = {}
    for x in (ans or {}).get("scenes") or []:
        i = x.get("scene")
        if not isinstance(i, int) or not (0 <= i < len(scenes)):
            continue
        for p in x.get("picks") or []:
            iid = back.get(str(p.get("image", "")).strip())
            if iid:
                out.setdefault(i, []).append((iid, int(p.get("sentence") or 1) - 1, p.get("why", ""),
                                              float(p.get("score") or 0.6)))
    return out


def heuristic_scores(sc, items) -> list[tuple[float, dict]]:
    st = toks(scene_text(sc))
    out = []
    for it in items:
        it_t = toks(item_text(it))
        common = st & it_t
        score = len(common) / (len(it_t) ** 0.5 + 1) if it_t else 0.0
        out.append((min(0.95, 0.25 + score * 0.35) if common else 0.15, it))
    out.sort(key=lambda x: -x[0])
    return out


def assign(scenes: list[dict], items: list[dict], ai: dict | None = None, allow_reuse: bool = False) -> dict:
    """Ghép và ép luật cứng. Ghi shots (kèm 'alts' để màn duyệt đổi nhanh) vào từng cảnh. Trả thống kê."""
    used, flagged = set(), 0
    by_id = {it["id"]: it for it in items}
    order = [it["id"] for it in items]
    pos = {iid: k for k, iid in enumerate(order)}
    stats = {"scenes": 0, "shots": 0, "flagged": 0, "conflicts": 0}
    last_pos = [0]
    for i, sc in enumerate(scenes):
        dur = est_dur(sc)
        n = slots_for(sc, dur)
        if sc.get("layout") == "bia":
            sc["shots"] = []
            continue
        if n == 0:
            sc["shots"] = []
            continue
        n = max(1 if sc.get("layout") not in SLOTS else n, min(n, int(dur // 2.5)) if sc.get("layout") not in SLOTS
                else n)
        say = sc.get("say") or []
        cands = []
        for iid, sk, why, score in (ai or {}).get(i, []):
            if iid in by_id:
                cands.append((score, by_id[iid], sk, why))
        hs = heuristic_scores(sc, items)
        for score, it in hs:
            # ảnh nằm gần chỗ đang dùng trong thư mục được cộng điểm nhẹ: giữ thứ tự sự kiện
            near = 0.08 if abs(pos[it["id"]] - last_pos[0]) < 8 else 0.0
            cands.append((score * (0.8 if ai else 1.0) + near, it, None, ""))
        picks, seen = [], set()
        alts = []
        for score, it, sk, why in sorted(cands, key=lambda x: -x[0]):
            if it["id"] in seen:
                continue
            seen.add(it["id"])
            bad = conflict(it, sc)
            if bad:
                stats["conflicts"] += 1
                continue
            if (it["id"] in used and not allow_reuse) or (it.get("sharp", 100) < 15 and len(items) > 3 * len(scenes)):
                if len(alts) < 5 and it["id"] not in used:
                    alts.append(it["id"])
                continue
            if len(picks) < n:
                picks.append((score, it, sk, why))
            elif len(alts) < 5:
                alts.append(it["id"])
        if len(picks) < n:          # thiếu: lấy ảnh chưa dùng theo thứ tự thư mục, đánh dấu cho anh xem
            for iid in order[last_pos[0]:] + order[:last_pos[0]]:
                if len(picks) >= n:
                    break
                it = by_id[iid]
                if iid not in used and iid not in [p[1]["id"] for p in picks] and not conflict(it, sc):
                    picks.append((0.2, it, None, "Không tìm được ảnh đúng ý, tạm lấy ảnh kế tiếp"))
        shots = []
        for k, (score, it, sk, why) in enumerate(picks):
            used.add(it["id"])
            last_pos[0] = pos[it["id"]]
            j = sk if isinstance(sk, int) and 0 <= sk < len(say) else min(len(say) - 1, int(k * len(say) / max(1, len(picks))))
            frac = 0.0 if (k == 0 or j != (min(len(say) - 1, int((k - 1) * len(say) / max(1, len(picks)))))) else 0.5
            sh = {"src": it["id"], "type": it["type"], "at": [say[j]["id"], frac] if say else None,
                  "focus": focus_of(it), "move": ("vao", "ra", "phai", "vao", "trai")[(i + k) % 5],
                  "why": why or "", "score": round(float(score), 2)}
            if it["type"] == "video":
                sh["in"] = float(it.get("in", 0))
                sh["mute"] = True
            if score < 0.5:
                sh["flag"] = why or "Ghép chưa chắc chắn, anh xem lại"
                flagged += 1
            shots.append(sh)
        shots.sort(key=lambda s: ([x["id"] for x in say].index(s["at"][0]) if s.get("at") else 0, s["at"][1]
                                  if s.get("at") else 0))
        if shots:
            shots[0]["at"] = [say[0]["id"], 0.0] if say else None
        sc["shots"] = shots
        sc["alts"] = alts
        stats["scenes"] += 1
        stats["shots"] += len(shots)
    stats["flagged"] = flagged
    return stats


def check(scenes: list[dict], items: dict, durations: dict | None = None) -> list[str]:
    """Kiểm sau khi ghép: ảnh trùng, ảnh hiện quá ngắn. durations: {mã câu: (start, end)} nếu đã có giọng."""
    msgs, seen = [], {}
    for i, sc in enumerate(scenes):
        for sh in sc.get("shots") or []:
            if sh.get("src") in seen and not sh.get("reuse_ok"):
                msgs.append(f"Cảnh {i + 1}: ảnh đã dùng ở cảnh {seen[sh['src']] + 1}")
            seen.setdefault(sh.get("src"), i)
        if durations and sc.get("shots") and sc.get("layout") not in SLOTS:
            ts = []
            for sh in sc["shots"]:
                a = durations.get(str((sh.get("at") or [None])[0]))
                if a:
                    ts.append(a[0] + (a[1] - a[0]) * float(sh["at"][1]))
            ids = [s["id"] for s in sc.get("say") or []]
            if ids and ts:
                end = durations.get(ids[-1], (0, 0))[1]
                ts.append(end)
                for k in range(len(ts) - 1):
                    if ts[k + 1] - ts[k] < 2.4:
                        msgs.append(f"Cảnh {i + 1}: ảnh thứ {k + 1} chỉ hiện {ts[k + 1] - ts[k]:.1f} giây")
    return msgs


def spread_shots(sc, durations: dict, min_len: float = 2.5) -> None:
    """Sau khi có giọng: dời mốc ảnh để mỗi ảnh hiện ít nhất min_len giây; ảnh thừa bỏ bớt (đưa vào alts)."""
    shots = sc.get("shots") or []
    ids = [s["id"] for s in sc.get("say") or []]
    if len(shots) < 2 or not ids or sc.get("layout") in SLOTS:
        return
    a = durations.get(ids[0], (0, 0))[0]
    b = durations.get(ids[-1], (0, 0))[1]
    if b <= a:
        return
    n = max(1, min(len(shots), int((b - a) // min_len)))
    if n < len(shots):
        extra = shots[n:]
        sc["alts"] = [s["src"] for s in extra] + list(sc.get("alts") or [])
        shots = shots[:n]
        sc["shots"] = shots

    def t_of(sh):
        q = durations.get(str(sh["at"][0])) if sh.get("at") else None
        return q[0] + (q[1] - q[0]) * float(sh["at"][1]) if q else a
    last = a
    for k, sh in enumerate(shots):
        t = max(t_of(sh), last + (min_len if k else 0))
        if k == len(shots) - 1:
            t = min(t, b - min_len)
        # đổi lại về (câu, tỉ lệ)
        for sid in ids:
            s0, s1 = durations.get(sid, (0, 0))
            if s0 - 0.6 <= t <= s1 + 0.6 or sid == ids[-1]:
                sh["at"] = [sid, round(min(1.0, max(0.0, (t - s0) / max(0.1, s1 - s0))), 3)]
                break
        last = t
    shots[0]["at"] = [ids[0], 0.0]


_ = json
