"""Bóc lớp một bìa hoàn chỉnh (cách 3): tìm vùng chữ, logo, hình trang trí; tách từng dòng, từng từ và logo thành
lớp có viền trong suốt mịn; vá lại nền; tự kiểm.

AI chỉ giúp tìm vị trí và đọc chữ. Việc tách làm hoàn toàn trên máy (OpenCV). Không có AI thì tìm vùng chữ trên
máy hoặc anh khoanh tay.

Dấu tiếng Việt: mỗi nét nhỏ (dấu sắc, huyền, hỏi, ngã, mũ ở trên; dấu nặng ở dưới) được gán về đúng dòng có thân
chữ gần nó nhất theo chiều dọc và về đúng từ theo chiều ngang, nên dấu luôn hiện cùng lúc với chữ của nó.

Tự kiểm: ghép nền đã vá với các lớp phải gần như y hệt bìa gốc, và chỗ đã tách trên nền vá không còn vết chữ.
Không đạt thì ok = False: video giữ nguyên bìa gốc, chỉ thêm hiệu ứng nhẹ."""
from __future__ import annotations

import json
import os

import cv2
import numpy as np
from PIL import Image, ImageOps

# ------------------------------------------------------------------ đọc ảnh


def load(path: str) -> np.ndarray:
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    if max(im.size) > 2400:
        k = 2400 / max(im.size)
        im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    return np.asarray(im, np.uint8).copy()


# ------------------------------------------------------------------ tìm vùng chữ trên máy
def find_text_regions(img: np.ndarray, max_regions: int = 8) -> list[dict]:
    """Tìm các dòng chữ lớn trên máy (không cần AI): nét khác hẳn nền đã làm mờ, gom theo hàng ngang thành dòng,
    nới box lên trên và xuống dưới để lấy đủ dấu. Anh vẫn chỉnh, thêm, bỏ vùng được."""
    H, W = img.shape[:2]
    k = max(15, (min(H, W) // 14) | 1)
    med = cv2.medianBlur(img, k if k % 2 else k + 1)
    d = np.abs(img.astype(np.int16) - med.astype(np.int16)).max(2).astype(np.uint8)
    _, bw = cv2.threshold(d, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # bỏ nét mảnh của hoa văn nền: chữ to có nét dày hơn hẳn
    sw = max(2, min(H, W) // 240)
    bw = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (sw + 1, sw + 1)))
    con = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (max(9, W // 45), 3)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(con)
    boxes = []
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if h < H * 0.02 or h > H * 0.3 or w > W * 0.98 or w < W * 0.03:
            continue
        if a / (w * h) < 0.3:
            continue
        boxes.append([x, y, w, h])
    # gộp các mảnh cùng một hàng (chồng nhau theo chiều dọc, gần nhau theo chiều ngang)
    boxes.sort(key=lambda b: (b[1], b[0]))
    rows = []
    for b in boxes:
        for r in rows:
            ov = min(r[1] + r[3], b[1] + b[3]) - max(r[1], b[1])
            gap = max(b[0] - (r[0] + r[2]), r[0] - (b[0] + b[2]))
            if ov > 0.5 * min(r[3], b[3]) and gap < max(r[3], b[3]) * 1.5:
                x0, y0 = min(r[0], b[0]), min(r[1], b[1])
                x1, y1 = max(r[0] + r[2], b[0] + b[2]), max(r[1] + r[3], b[1] + b[3])
                r[:] = [x0, y0, x1 - x0, y1 - y0]
                break
        else:
            rows.append(list(b))
    out = []
    for x, y, w, h in rows:
        if w < h * 1.8:          # khối gần vuông: logo, huy hiệu (dòng chữ thì dài hơn hẳn chiều cao)
            m = int(max(w, h) * 0.2)
            out.append({"kind": "logo", "box": [int(max(0, x - m)), int(max(0, y - m)), int(min(W, w + 2 * m)),
                                                int(min(H, h + 2 * m))], "score": float(w * h)})
            continue
        m = int(h * 0.3)
        out.append({"kind": "text", "box": [int(max(0, x - m // 2)), int(max(0, y - m)), int(min(W, w + m)),
                                            int(min(H - max(0, y - m), h + 2 * m))], "score": float(w * h)})
    out.sort(key=lambda r: -r["score"])
    return sorted(out[:max_regions], key=lambda r: (r["box"][1], r["box"][0]))


# ------------------------------------------------------------------ AI tìm vùng
AI_SCHEMA = {"type": "object", "properties": {
    "lines": {"type": "array", "items": {"type": "object", "properties": {
        "text": {"type": "string"}, "box": {"type": "array", "items": {"type": "number"}}}, "required": ["box"]}},
    "logos": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}},
    "decos": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}}}, "required": ["lines"]}

AI_PROMPT = ("Ảnh này là bìa của một video. Tìm vị trí từng dòng chữ (chép nguyên văn chữ, đủ dấu tiếng Việt), "
             "logo hoặc huy hiệu, và các hình trang trí lớn tách rời. Mọi box ghi [x, y, rộng, cao] theo tỉ lệ 0..1 "
             "của ảnh, box dòng chữ bao trọn cả dấu ở trên và dưới. Chỉ tìm vị trí và đọc chữ, không mô tả.")


def ai_regions(gem, model, path: str) -> list[dict]:
    import base64
    im = Image.open(path).convert("RGB")
    im.thumbnail((1280, 1280))
    import io
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    W, H = Image.open(path).size
    ans = gem.generate(model, [{"text": AI_PROMPT}, {"inline_data": {"mime_type": "image/jpeg",
                                                                     "data": base64.b64encode(buf.getvalue()).decode()}}],
                       schema=AI_SCHEMA, temperature=0.1, max_tokens=4096) or {}

    def px(b):
        x, y, w, h = [float(v) for v in (list(b) + [0, 0, 0, 0])[:4]]
        return [int(x * W), int(y * H), max(2, int(w * W)), max(2, int(h * H))]
    out = [{"kind": "text", "box": px(x["box"]), "text": x.get("text", "")} for x in ans.get("lines") or []
           if x.get("box")]
    out += [{"kind": "logo", "box": px(b)} for b in ans.get("logos") or []]
    out += [{"kind": "deco", "box": px(b)} for b in ans.get("decos") or []]
    return out


# ------------------------------------------------------------------ tách chữ
def _pad(box, m, W, H):
    x, y, w, h = box
    x0, y0 = max(0, x - m), max(0, y - m)
    x1, y1 = min(W, x + w + m), min(H, y + h + m)
    return x0, y0, x1, y1


def text_alpha(img: np.ndarray, box, grow: bool = True) -> np.ndarray:
    """Độ trong suốt mịn của chữ trong một vùng (kèm viền và bóng sát chữ). Trả mảng cỡ cả ảnh, 0..1.

    1. Ước lượng nền: mặt cong bậc hai qua viền vùng (nền trơn, chuyển màu).
    2. Màu chữ chính: nhóm màu chiếm nhiều nhất trong các điểm khác nền (loại nét hoa văn mảnh của nền).
    3. Độ trong suốt theo khoảng cách màu tới màu chữ (giữ viền mịn chống răng cưa).
    4. Nới ra quanh nét chữ để lấy viền chữ và bóng đổ: điểm sát chữ mà khác hẳn nền đoán được."""
    H, W = img.shape[:2]
    m = max(4, int(min(box[2], box[3]) * 0.15))
    x0, y0, x1, y1 = _pad(box, m, W, H)
    lab = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_RGB2LAB).astype(np.float32)
    h, w = lab.shape[:2]
    border = np.zeros((h, w), bool)
    b = max(2, m // 2)
    border[:b], border[-b:], border[:, :b], border[:, -b:] = True, True, True, True
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    A = np.stack([np.ones_like(xx), xx / w, yy / h, (xx / w) ** 2, (yy / h) ** 2, xx * yy / (w * h)], -1)
    bgm = np.zeros_like(lab)
    for c in range(3):
        coef, *_ = np.linalg.lstsq(A[border], lab[..., c][border], rcond=None)
        bgm[..., c] = A @ coef
    noise = float(np.percentile(np.linalg.norm(lab[border] - bgm[border], axis=1), 90)) + 1e-3
    d = np.linalg.norm(lab - bgm, axis=2)
    cand = d > max(12.0, noise * 1.1)
    if cand.sum() < 20:
        return np.zeros((H, W), np.float32)
    # màu chữ chính
    pts = lab[cand]
    if len(pts) > 6000:
        pts = pts[np.random.default_rng(1).choice(len(pts), 6000, replace=False)]
    k = 3 if len(pts) > 60 else 1
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 0.5)
    _, lb, cen = cv2.kmeans(pts.astype(np.float32), k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(lb.ravel(), minlength=k)
    bgmean = bgm[border].mean(0)
    score = counts * (np.linalg.norm(cen - bgmean, axis=1) + 1) ** 1.5   # nhiều điểm và khác nền nhất: màu chữ
    ci = int(np.argmax(score))
    tc = cen[ci]
    spread = float(np.percentile(np.linalg.norm(pts[lb.ravel() == ci] - tc, axis=1), 80)) + 4
    dt = np.linalg.norm(lab - tc, axis=2)
    dbg = d
    # điểm thuộc chữ: gần màu chữ hơn là gần nền
    a = np.clip((dbg - 0.5 * dt) / np.maximum(1.0, 0.5 * dbg + 0.5 * dt), 0, 1)
    a = np.where(dt < spread * 1.6, a, a * np.clip(1.5 - dt / (spread * 3.2), 0, 1))
    core = (a > 0.55).astype(np.uint8)
    n, labs, st, _ = cv2.connectedComponentsWithStats(core, 8)
    keep = np.zeros(n, bool)
    if n > 1:
        big = st[1:, cv2.CC_STAT_AREA].max()
        for i in range(1, n):
            ar = st[i, cv2.CC_STAT_AREA]
            elong = max(st[i, 2], st[i, 3]) / max(1, min(st[i, 2], st[i, 3]))
            if ar >= max(3, big * 0.004) and not (elong > 12 and ar < big * 0.05):
                keep[i] = True
    km = keep[labs].astype(np.uint8)
    a = a * (cv2.dilate(km, np.ones((3, 3), np.uint8)) > 0)
    if not grow:
        full = np.zeros((H, W), np.float32)
        bx0, by0 = box[0] - x0, box[1] - y0
        inside = np.zeros((h, w), np.float32)
        inside[max(0, by0):by0 + box[3], max(0, bx0):bx0 + box[2]] = 1
        full[y0:y1, x0:x1] = a * inside
        return full
    # viền chữ, bóng đổ: điểm sát nét chữ và khác nền
    r = max(2, int(min(box[3], box[2]) * 0.18))
    near = cv2.dilate(km, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0
    if noise > 22:            # nền có hoa văn: đoán nền bằng cách vá cả vùng sát chữ rồi so
        guess = shift_fill(img[y0:y1, x0:x1], near.astype(np.uint8))
        dg = np.linalg.norm(lab - cv2.cvtColor(guess, cv2.COLOR_RGB2LAB).astype(np.float32), axis=2)
    else:
        dg = d
    lo = max(8.0, min(noise, 30) * 0.8)
    edge = np.clip((dg - lo) / 18.0, 0, 1) * near
    a = np.maximum(a, edge)
    inside = np.zeros((h, w), np.float32)
    inside[box[1] - y0:box[1] - y0 + box[3], box[0] - x0:box[0] - x0 + box[2]] = 1
    inside = cv2.GaussianBlur(inside, (0, 0), 1.0)
    full = np.zeros((H, W), np.float32)
    full[y0:y1, x0:x1] = a * inside
    return full


def object_alpha(img: np.ndarray, box) -> np.ndarray:
    """Logo, hình trang trí: tách bằng GrabCut trong khung, viền làm mịn."""
    H, W = img.shape[:2]
    x, y, w, h = box
    x, y = max(0, x), max(0, y)
    w, h = min(w, W - x), min(h, H - y)
    if w < 6 or h < 6:
        return np.zeros((H, W), np.float32)
    m = np.zeros((H, W), np.uint8)
    bg, fg = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    try:
        cv2.grabCut(img[..., ::-1].copy(), m, (x, y, w, h), bg, fg, 5, cv2.GC_INIT_WITH_RECT)
    except cv2.error:
        return np.zeros((H, W), np.float32)
    a = np.where((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD), 1.0, 0.0).astype(np.float32)
    a = cv2.GaussianBlur(a, (0, 0), 0.9)
    return a


# ------------------------------------------------------------------ dòng, từ, dấu
def assign_lines(alpha: np.ndarray, regions: list[dict]):
    """Mỗi vùng chữ là một dòng. Nét nằm gọn trong một vùng thuộc dòng đó; nét nhỏ nằm giữa hai vùng (dấu) thì:
    ở trên thân chữ của dòng dưới (sắc, huyền, hỏi, ngã, mũ) về dòng dưới, sát dưới dòng trên (dấu nặng) về dòng
    trên. Trả (nhãn thành phần, {thành phần: dòng})."""
    core = (alpha > 0.3).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(core, 8)
    boxes = [r["box"] for r in regions]

    def inter(c, b):
        x, y, w, h = st[c, 0], st[c, 1], st[c, 2], st[c, 3]
        return max(0, min(x + w, b[0] + b[2]) - max(x, b[0])) * max(0, min(y + h, b[1] + b[3]) - max(y, b[1]))
    owner, body = {}, {k: [1e9, -1e9] for k in range(len(boxes))}
    hs = [boxes[k][3] for k in range(len(boxes))]
    pending = []
    for c in range(1, n):
        cand = [k for k in range(len(boxes)) if inter(c, boxes[k]) > 0]
        if not cand:
            continue
        if len(cand) == 1:
            owner[c] = cand[0]
            if st[c, 3] > hs[cand[0]] * 0.35:
                body[cand[0]][0] = min(body[cand[0]][0], st[c, 1])
                body[cand[0]][1] = max(body[cand[0]][1], st[c, 1] + st[c, 3])
        else:
            pending.append((c, cand))
    for c, cand in pending:
        cy = st[c, 1] + st[c, 3] / 2
        best, bd = cand[0], 1e9
        for k in cand:
            top, bot = body[k]
            lh = max(4, (bot - top) if bot > top else hs[k])
            if top <= cy <= bot:
                dist = 0
            elif cy < top:
                dist = (top - cy) / lh                     # dấu ở trên thân chữ
            else:
                dist = (cy - bot) / lh * (1.0 if cy - bot < lh * 0.35 else 4.0)   # dấu nặng
            if dist < bd:
                best, bd = k, dist
        owner[c] = best
    return lab, owner


def word_spans(prof: np.ndarray, lh: float, k_words: int = 0) -> list[tuple[int, int]]:
    """Chia một dòng thành từ theo khoảng trống trong biểu đồ cột (dấu nằm cùng cột với chữ của nó)."""
    nz = np.where(prof > 0)[0]
    if len(nz) == 0:
        return []
    x0, x1 = int(nz[0]), int(nz[-1]) + 1
    thr = max(1e-6, prof.max() * 0.1)
    empty = prof < thr
    gaps, i = [], x0
    while i < x1:
        if empty[i]:
            j = i
            while j < x1 and empty[j]:
                j += 1
            gaps.append((j - i, i, j))
            i = j
        else:
            i += 1
    if k_words and k_words > 1:
        cut = sorted(gaps, key=lambda g: -g[0])[:k_words - 1]
    else:
        cut = [g for g in gaps if g[0] >= lh * 0.2]
    cut.sort(key=lambda g: g[1])
    spans, a = [], x0
    for _, i, j in cut:
        spans.append((a, i))
        a = j
    spans.append((a, x1))
    return [(p, q) for p, q in spans if q - p > 1]


def split_lines_words(alpha: np.ndarray, regions: list[dict], seg: np.ndarray | None = None) -> list[dict]:
    """Chia nét chữ thành dòng (theo vùng) và từ. seg: nét chữ chính (theo màu) dùng để tìm khoảng trống giữa
    các từ; alpha: lớp đầy đủ (kèm viền, bóng). Trả [{"line", "word", "box", "mask"}]."""
    regions = sorted(regions, key=lambda r: (r["box"][1], r["box"][0]))
    seg = alpha if seg is None else seg
    lab, owner = assign_lines(seg, regions)
    H, W = alpha.shape
    out = []
    for li, r in enumerate(regions):
        comps = [c for c, k in owner.items() if k == li]
        if not comps:
            continue
        m = np.isin(lab, comps)
        sm = seg * m
        ys = np.where(sm.max(1) > 0.3)[0]
        if len(ys) == 0:
            continue
        y0, y1 = int(ys[0]), int(ys[-1]) + 1
        prof = (sm[y0:y1] > 0.5).sum(0).astype(np.float32)
        x, y, w, h = r["box"]
        m = np.zeros_like(m)
        m[max(0, y):y + h, max(0, x):x + w] = True      # lớp từ lấy mọi nét trong dòng (cả viền, bóng)
        for c, k in owner.items():                       # trừ dấu đã gán cho dòng khác
            if k != li:
                m[lab == c] = False
        la = alpha * m
        k = len((r.get("text") or "").split())
        spans = word_spans(prof, y1 - y0, k)
        cuts = [max(0, x)] + [(spans[i][1] + spans[i + 1][0]) // 2 for i in range(len(spans) - 1)] + [min(W, x + w)]
        spans = [(cuts[i], cuts[i + 1]) for i in range(len(spans))]   # mỗi từ lấy hết đến giữa khoảng trống
        for wi, (a, b) in enumerate(spans):
            wm = np.zeros_like(m)
            wm[:, a:b] = m[:, a:b]
            yy = np.where((la[:, a:b] > 0.05).any(1))[0]
            if len(yy) == 0:
                continue
            out.append({"line": li, "word": wi, "box": [int(a), int(yy[0]), int(b - a), int(yy[-1] - yy[0] + 1)],
                        "mask": wm})
    return out


# ------------------------------------------------------------------ vá nền và lớp
def _best_shift(img, m, blob, rng):
    """Tìm độ dịch (dx, dy) mà dải nền quanh mảnh khớp nhất với chỗ chép. None nếu không có chỗ hợp."""
    H, W = m.shape
    ys, xs = np.where(blob)
    y, x, h, w = ys.min(), xs.min(), ys.max() - ys.min() + 1, xs.max() - xs.min() + 1
    band = cv2.dilate(blob.astype(np.uint8), np.ones((13, 13), np.uint8)).astype(bool) & ~(m > 0)
    by, bx = np.where(band)
    if len(by) < 20:
        return None
    sel = rng.choice(len(by), min(1500, len(by)), replace=False)
    by, bx = by[sel], bx[sel]
    ref = img[by, bx].astype(np.float32)
    best, bsc = None, 1e18
    sy0, sx0 = max(1, h // 6), max(1, min(w, 3 * h) // 16)
    for dy in range(-2 * h, 2 * h + 1, sy0):
        for dx in range(-3 * max(w, h), 3 * max(w, h) + 1, sx0):
            if abs(dx) < w * 0.6 and abs(dy) < h * 0.6:
                continue
            if y + dy < 0 or y + h + dy > H or x + dx < 0 or x + w + dx > W:
                continue
            sy, sx = by + dy, bx + dx
            ok = (sy >= 0) & (sy < H) & (sx >= 0) & (sx < W)
            if ok.mean() < 0.95:
                continue
            if m[ys + dy, xs + dx].any():
                continue          # chỗ chép từ đó cũng có chữ
            sc = float(((img[sy[ok], sx[ok]].astype(np.float32) - ref[ok]) ** 2).mean())
            if sc < bsc:
                best, bsc = (dx, dy), sc
    noise = float(ref.std()) + 1
    if best is None or bsc > (noise * 0.9) ** 2 + 60:
        return None
    return best


def shift_fill(img: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Vá vùng mask bằng cách chép nền từ chỗ khác của chính ảnh. Vùng dài chia thành từng khúc, mỗi khúc tìm
    chỗ chép riêng (hợp nền hoa văn lặp, ảnh phong cảnh); khúc không có chỗ hợp thì vá trơn. Sau đó dán cả vùng
    theo kiểu Poisson để màu nối liền với nền thật xung quanh."""
    H, W = mask.shape
    m = (mask > 0).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((15, 15), np.uint8)), 8)
    tel = cv2.inpaint(img, m * 255, 5, cv2.INPAINT_TELEA)
    rng = np.random.default_rng(2)
    out = img.copy()
    for i in range(1, n):
        x, y, w, h = st[i, :4]
        blob = (lab == i) & (m > 0)
        src = tel.copy()
        step = max(16, int(h * 1.5))
        parts = [blob] if w <= step * 1.5 else []
        if not parts:
            for a in range(x, x + w, step):
                part = blob.copy()
                part[:, :a] = False
                part[:, a + step:] = False
                if part.any():
                    parts.append(part)
        for part in parts:
            sh = _best_shift(img, m, part, rng)
            if sh is not None:
                yy, xx = np.where(part)
                src[yy, xx] = img[yy + sh[1], xx + sh[0]]
        p = 4
        X0, Y0, X1, Y1 = max(1, x - p), max(1, y - p), min(W - 1, x + w + p), min(H - 1, y + h + p)
        msk = cv2.dilate(blob[Y0:Y1, X0:X1].astype(np.uint8) * 255, np.ones((5, 5), np.uint8))
        msk[0, :] = msk[-1, :] = 0
        msk[:, 0] = msk[:, -1] = 0
        yy, xx = np.where(blob)
        try:
            cl = cv2.seamlessClone(np.ascontiguousarray(src[Y0:Y1, X0:X1]), img, msk,
                                   ((X0 + X1) // 2, (Y0 + Y1) // 2), cv2.NORMAL_CLONE)
            out[yy, xx] = cl[yy, xx]
        except cv2.error:
            out[yy, xx] = src[yy, xx]
    edge = cv2.dilate(m, np.ones((3, 3), np.uint8)) - cv2.erode(m, np.ones((3, 3), np.uint8))
    sm = cv2.GaussianBlur(out, (0, 0), 1.0)
    out[edge > 0] = sm[edge > 0]
    return out


def inpaint(img: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    m = (alpha > 0.04).astype(np.uint8) * 255
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)), iterations=2)
    return shift_fill(img, m)


def unmix(img, bg, a):
    """Màu thật của lớp chữ: tách màu nền cũ ra khỏi điểm ảnh viền, để chữ không còn quầng nền."""
    a3 = np.maximum(a, 1e-3)[..., None]
    c = (img.astype(np.float32) - (1 - a[..., None]) * bg.astype(np.float32)) / a3
    return np.clip(c, 0, 255).astype(np.uint8)


def layer_png(img, bg, alpha, mask_bool, box, path):
    x, y, w, h = box
    pad = 3
    H, W = img.shape[:2]
    x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(W, x + w + pad), min(H, y + h + pad)
    a = alpha[y0:y1, x0:x1] * mask_bool[y0:y1, x0:x1]
    rgb = unmix(img[y0:y1, x0:x1], bg[y0:y1, x0:x1], a)
    rgba = np.dstack([rgb, (np.clip(a, 0, 1) * 255).astype(np.uint8)])
    Image.fromarray(rgba, "RGBA").save(path)
    return [int(x0), int(y0), int(x1 - x0), int(y1 - y0)]


def diff_alpha(img, clean, near, lo=10.0, hi=34.0):
    """Độ trong suốt theo độ khác giữa bìa gốc và nền đã vá (cả viền, bóng chữ), chỉ trong vùng sát chữ."""
    a = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(np.float32)
    b = cv2.cvtColor(clean, cv2.COLOR_RGB2LAB).astype(np.float32)
    d = np.linalg.norm(a - b, axis=2)
    al = np.clip((d - lo) / (hi - lo), 0, 1) * near
    return cv2.GaussianBlur(al.astype(np.float32), (0, 0), 0.6) * near


def split(path: str, regions: list[dict], out_dir: str) -> dict:
    """Bóc lớp bìa theo các vùng (từ AI, tìm trên máy, hoặc anh khoanh). Trả mô tả bìa cho cách 3:
    {"mode": "boc", "orig", "clean_bg", "layers": [...], "ok", "check": {...}}.

    1. Tìm nét chữ chính trong từng vùng (theo màu), tách logo và hình trang trí (GrabCut).
    2. Vá nền cả vùng sát chữ và sát logo (chép nền từ chỗ khác của bìa, chỗ khó thì vá trơn).
    3. Độ trong suốt của lớp = độ khác giữa bìa gốc và nền đã vá: lấy đủ viền chữ, bóng chữ, dấu.
    4. Chia dòng, từ (dấu đi cùng chữ), lưu mỗi từ, logo, hình trang trí thành một lớp PNG; tự kiểm."""
    os.makedirs(out_dir, exist_ok=True)
    img = load(path)
    H, W = img.shape[:2]
    objs_box = [r["box"] for r in regions if r.get("kind") in ("logo", "deco") and not r.get("off")]

    def inside_obj(b):
        for o in objs_box:
            iw = min(b[0] + b[2], o[0] + o[2]) - max(b[0], o[0])
            ih = min(b[1] + b[3], o[1] + o[3]) - max(b[1], o[1])
            if iw > 0 and ih > 0 and iw * ih > 0.6 * b[2] * b[3]:
                return True
        return False
    texts = [r for r in regions if r.get("kind") == "text" and not r.get("off") and not inside_obj(r["box"])]
    near = np.zeros((H, W), np.uint8)
    text_core = np.zeros((H, W), np.float32)
    for r in texts:
        a0 = text_alpha(img, r["box"], grow=False)
        text_core = np.maximum(text_core, a0)
        rr = max(3, int(min(r["box"][2], r["box"][3]) * 0.2))
        nb = cv2.dilate((a0 > 0.3).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rr + 1,) * 2))
        x, y, w, h = r["box"]
        clip = np.zeros_like(nb)
        clip[max(0, y):y + h, max(0, x):x + w] = 1
        near = np.maximum(near, nb * clip)
    objs = []
    for r in regions:
        if r.get("kind") in ("logo", "deco") and not r.get("off"):
            a = object_alpha(img, r["box"])
            objs.append((r, a))
            near = np.maximum(near, cv2.dilate((a > 0.1).astype(np.uint8), np.ones((7, 7), np.uint8)))
    bg = shift_fill(img, near)
    clean = os.path.join(out_dir, "nen_da_va.png")
    Image.fromarray(bg).save(clean)
    text_near = np.zeros((H, W), np.float32)
    for r in texts:
        x, y, w, h = r["box"]
        text_near[max(0, y):y + h, max(0, x):x + w] = 1
    # lớp chữ chỉ lấy sát nét chữ (đủ viền, bóng), không kéo theo mảng hoa văn nền chỗ vá khác bìa gốc
    tight = np.zeros((H, W), np.uint8)
    for r in texts:
        x, y, w, h = r["box"]
        rr = max(2, int(min(w, h) * 0.1))
        sub = np.zeros((H, W), np.uint8)
        sub[max(0, y):y + h, max(0, x):x + w] = (text_core[max(0, y):y + h, max(0, x):x + w] > 0.3)
        tight = np.maximum(tight, cv2.dilate(sub, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rr + 1,) * 2)))
    soft = cv2.GaussianBlur(tight.astype(np.float32), (0, 0), 1.5)
    text_a = diff_alpha(img, bg, (near > 0) * text_near) * np.clip(soft * 1.6, 0, 1)
    layers = []
    words = split_lines_words(text_a, texts, text_core) if texts else []
    line_texts = {}
    for k, r in enumerate(sorted(texts, key=lambda r: (r["box"][1], r["box"][0]))):
        if r.get("text"):
            line_texts[k] = r["text"].split()
    for wd in words:
        fn = os.path.join(out_dir, f"chu_{wd['line']:02d}_{wd['word']:02d}.png")
        box = layer_png(img, bg, text_a, wd["mask"], wd["box"], fn)
        tw = line_texts.get(wd["line"]) or []
        layers.append({"kind": "text", "line": wd["line"], "word": wd["word"], "box": box, "path": fn,
                       "text": tw[wd["word"]] if wd["word"] < len(tw) else ""})
    for k, (r, a) in enumerate(objs):
        fn = os.path.join(out_dir, f"{r['kind']}_{k:02d}.png")
        oa = np.maximum(a, diff_alpha(img, bg, cv2.dilate((a > 0.1).astype(np.uint8), np.ones((7, 7), np.uint8))))
        box = layer_png(img, bg, oa, np.ones_like(a, bool), r["box"], fn)
        layers.append({"kind": r["kind"], "box": box, "path": fn})
    chk = self_check(img, bg, layers, text_a)
    res = {"mode": "boc", "orig": path, "clean_bg": clean, "layers": layers, "regions": regions,
           "ok": chk["ok"], "check": chk, "size": [W, H]}
    with open(os.path.join(out_dir, "bia.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    _ = text_core
    return res


def compose(bg: np.ndarray, layers: list[dict]) -> np.ndarray:
    out = bg.astype(np.float32).copy()
    for L in layers:
        if L.get("off") or not os.path.exists(L.get("path", "")):
            continue
        a = np.asarray(Image.open(L["path"]).convert("RGBA")).astype(np.float32)
        x, y, w, h = L["box"]
        sl = out[y:y + h, x:x + w]
        aa = a[:sl.shape[0], :sl.shape[1], 3:] / 255
        sl[:] = sl * (1 - aa) + a[:sl.shape[0], :sl.shape[1], :3] * aa
    return np.clip(out, 0, 255).astype(np.uint8)


def _hf(g):
    return np.abs(g - cv2.medianBlur(g, 9).astype(np.float32))


def self_check(img, bg, layers, text_a) -> dict:
    """Ghép lại phải gần y hệt bìa gốc; nền vá không còn vết chữ, không lem (vá mờ giữa nền có hoa văn)."""
    comp = compose(bg, layers)
    diff = np.abs(comp.astype(np.float32) - img.astype(np.float32)).mean(2)
    mse = float((diff ** 2).mean())
    psnr = 99.0 if mse <= 1e-6 else float(10 * np.log10(255 ** 2 / mse))
    region = cv2.dilate((text_a > 0.05).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    textless = ~(cv2.dilate((text_a > 0.02).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
    for L in layers:
        if L.get("kind") in ("logo", "deco") and not L.get("off"):
            x, y, w, h = L["box"]
            textless[max(0, y):y + h, max(0, x):x + w] = False
    reg_err = float(diff[region].mean()) if region.any() else 0.0
    g = cv2.cvtColor(bg, cv2.COLOR_RGB2GRAY)
    go = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    hf = _hf(g)
    hfo = _hf(go)
    ghost, smear = 0.0, 9.0
    H, W = g.shape
    for L in layers:
        if L.get("kind") != "text":
            continue
        x, y, w, h = L["box"]
        x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
        m = max(6, h)
        X0, Y0, X1, Y1 = max(0, x0 - m), max(0, y0 - m), min(W, x1 + m), min(H, y1 + m)
        ringm = np.ones((Y1 - Y0, X1 - X0), bool)
        ringm[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = False
        ringm &= textless[Y0:Y1, X0:X1]          # vòng quanh từ: bỏ chỗ có chữ khác (chữ không phải hoa văn nền)
        e_in = float(hf[y0:y1, x0:x1].mean())
        e_ring = float(hfo[Y0:Y1, X0:X1][ringm].mean()) if ringm.any() else 0.0
        # vết: nền vá trong box gắt hơn hẳn nền quanh đó (còn nét chữ, bóng chữ)
        ghost = max(ghost, e_in / max(e_ring, 1.5))
        # lem: nền quanh có hoa văn rõ mà chỗ vá lại trơn mờ
        if e_ring > 2.5:
            smear = min(smear, e_in / e_ring)
    odd = 0.0
    for L in layers:
        if L.get("kind") != "text":
            continue
        x, y, w, h = L["box"]
        x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
        m = max(8, h)
        X0, Y0, X1, Y1 = max(0, x0 - m), max(0, y0 - m), min(W, x1 + m), min(H, y1 + m)
        ringm = np.ones((Y1 - Y0, X1 - X0), bool)
        ringm[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = False
        ringm &= textless[Y0:Y1, X0:X1]          # vòng quanh từ: bỏ chỗ có chữ khác (chữ không phải hoa văn nền)
        rp = cv2.cvtColor(img[Y0:Y1, X0:X1], cv2.COLOR_RGB2LAB)[ringm].astype(np.float32)
        bp = cv2.cvtColor(bg[y0:y1, x0:x1], cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
        if len(rp) < 30 or len(bp) < 30:
            continue
        rp = rp[np.random.default_rng(3).choice(len(rp), min(3000, len(rp)), replace=False)]
        k = 8
        _, _, pal = cv2.kmeans(rp, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 15, 1.0), 2,
                               cv2.KMEANS_PP_CENTERS)
        dmin = np.min(np.linalg.norm(bp[:, None, :] - pal[None], axis=2), 1)
        tol = np.percentile(np.min(np.linalg.norm(rp[:, None, :] - pal[None], axis=2), 1), 97) + 6
        # màu của chính lớp chữ (nét, viền, bóng): điểm nền vá giống màu chữ hơn giống nền quanh là vết chữ còn sót
        try:
            la = np.asarray(Image.open(L["path"]).convert("RGBA"))
            lp = la[..., :3][la[..., 3] > 160].reshape(-1, 1, 3)
        except Exception:  # noqa: BLE001
            lp = np.zeros((0, 1, 3), np.uint8)
        if len(lp) >= 20:
            lp = cv2.cvtColor(lp, cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
            lp = lp[np.random.default_rng(4).choice(len(lp), min(2000, len(lp)), replace=False)]
            _, _, lc = cv2.kmeans(lp, min(3, len(lp)), None,
                                  (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 15, 1.0), 2, cv2.KMEANS_PP_CENTERS)
            dl = np.min(np.linalg.norm(bp[:, None, :] - lc[None], axis=2), 1)
            bad = (dmin > max(tol, 20)) & (dl < dmin)
        else:
            bad = dmin > max(tol, 20)
        odd = max(odd, float(bad.mean()))
    resid = 0.0
    if region.any():
        core = text_a > 0.8
        ring = cv2.dilate(region.astype(np.uint8), np.ones((31, 31), np.uint8)).astype(bool) & ~region
        if core.any():
            tc = img[core].astype(np.float32).mean(0)
            dd = np.linalg.norm(bg[region].astype(np.float32) - tc, axis=1)
            sd = np.linalg.norm(img[ring].astype(np.float32) - tc, axis=1) if ring.any() else dd
            thr = max(18.0, float(np.percentile(sd, 5)) * 0.8)
            resid = float((dd < thr).mean())
    has_text = any(L.get("kind") == "text" for L in layers)
    why = [] if has_text else ["không tìm thấy chữ để tách"]
    if psnr < 34 or reg_err > 7.0:
        why.append("ghép lại chưa giống bìa gốc")
    if ghost > 1.8 or resid > 0.06 or odd > 0.03:
        why.append("nền đã vá còn vết chữ")
    if smear < 0.45:
        why.append("nền có hoa văn, chỗ vá bị lem")
    return {"ok": not why, "psnr": round(psnr, 1), "region_err": round(reg_err, 2), "ghost": round(ghost, 2),
            "smear": round(smear, 2), "residue": round(resid, 3), "odd": round(odd, 3), "why": ", ".join(why)}


def retype(res: dict) -> dict:
    """'Gõ lại chữ': dùng nền đã vá và chữ mới (gõ tay) ở đúng chỗ dòng cũ, cỡ theo chiều cao dòng.
    Trả mô tả bìa cách 2 (ảnh nền của anh) để sửa tiếp chữ, màu, kiểu chữ."""
    W, H = res.get("size") or Image.open(res["clean_bg"]).size
    lines = {}
    for L in res.get("layers") or []:
        if L.get("kind") == "text":
            lines.setdefault(L["line"], []).append(L)
    out = []
    for li in sorted(lines):
        ws = sorted(lines[li], key=lambda z: z["word"])
        x0 = min(z["box"][0] for z in ws)
        y0 = min(z["box"][1] for z in ws)
        x1 = max(z["box"][0] + z["box"][2] for z in ws)
        y1 = max(z["box"][1] + z["box"][3] for z in ws)
        col = "#ffffff"
        try:
            a = np.asarray(Image.open(ws[0]["path"]).convert("RGBA")).astype(np.float32)
            m = a[..., 3] > 200
            if m.sum() > 10:
                px = a[..., :3][m].astype(np.float32)
                _, lb, cen = cv2.kmeans(px, 2, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 10, 1.0),
                                        2, cv2.KMEANS_PP_CENTERS)
                c = cen[int(np.argmax(np.bincount(lb.ravel(), minlength=2)))]     # màu nét chữ (nhiều điểm nhất)
                col = "#%02x%02x%02x" % tuple(int(v) for v in c)
        except Exception:  # noqa: BLE001
            pass
        out.append({"text": " ".join(z.get("text", "") for z in ws).strip() or "Chữ mới",
                    "x": (x0 + x1) / 2 / W, "y": (y0 + y1) / 2 / H, "size": round((y1 - y0) / H * 0.82, 4),
                    "color": col, "anchor": "mm", "role": "title"})
    logo = next((L for L in res.get("layers") or [] if L.get("kind") == "logo"), None)
    cv = {"mode": "nen", "bg": res["clean_bg"], "lines": out}
    if logo:
        x, y, w, h = logo["box"]
        cv["logo"] = logo["path"]
        cv["logo_box"] = {"x": (x + w / 2) / W, "y": (y + h / 2) / H, "h": h / H}
        cv["use_brand_logo"] = False
    return cv


# ------------------------------------------------------------------ sửa lớp sau khi bóc
def _rgba(L):
    return np.asarray(Image.open(L["path"]).convert("RGBA")).astype(np.float32) / 255


def merge_layers(res: dict, idx: list[int]) -> dict:
    """Gộp các lớp chọn thành một lớp (vd hai mảnh của một từ, hoặc cả dòng). Lớp gộp giữ dòng, từ của lớp đầu."""
    idx = sorted(set(i for i in idx if 0 <= i < len(res["layers"])))
    if len(idx) < 2:
        return res
    Ls = [res["layers"][i] for i in idx]
    x0 = min(L["box"][0] for L in Ls)
    y0 = min(L["box"][1] for L in Ls)
    x1 = max(L["box"][0] + L["box"][2] for L in Ls)
    y1 = max(L["box"][1] + L["box"][3] for L in Ls)
    acc = np.zeros((y1 - y0, x1 - x0, 4), np.float32)
    for L in Ls:
        a = _rgba(L)
        x, y = L["box"][0] - x0, L["box"][1] - y0
        h, w = a.shape[:2]
        dst = acc[y:y + h, x:x + w]
        al = a[..., 3:4]
        dst[..., :3] = a[..., :3] * al + dst[..., :3] * (1 - al)
        dst[..., 3:4] = al + dst[..., 3:4] * (1 - al)
    rgb = np.clip(np.where(acc[..., 3:4] > 1e-4, acc[..., :3] / np.maximum(acc[..., 3:4], 1e-4), 0), 0, 1)
    out = np.dstack([rgb, acc[..., 3]])
    first = Ls[0]
    fn = os.path.splitext(first["path"])[0] + "_gop.png"
    Image.fromarray((out * 255).astype(np.uint8), "RGBA").save(fn)
    new = dict(first, box=[int(x0), int(y0), int(x1 - x0), int(y1 - y0)], path=fn,
               text=" ".join(L.get("text", "") for L in Ls if L.get("text")).strip())
    keep = [L for i, L in enumerate(res["layers"]) if i not in idx]
    keep.insert(idx[0], new)
    res = dict(res, layers=_renumber(keep))
    return res


def split_layer(res: dict, i: int) -> dict:
    """Tách một lớp làm hai ở khoảng trống dọc lớn nhất (vd hai từ dính nhau)."""
    L = res["layers"][i]
    a = _rgba(L)
    prof = (a[..., 3] > 0.3).sum(0).astype(np.float32)
    nz = np.where(prof > 0)[0]
    if len(nz) < 4:
        return res
    lo, hi = nz[0] + len(nz) // 6, nz[-1] - len(nz) // 6
    if hi <= lo:
        return res
    cut = int(lo + np.argmin(prof[lo:hi]))
    parts = []
    for k, (p0, p1) in enumerate(((0, cut), (cut, a.shape[1]))):
        sub = a[:, p0:p1]
        fn = os.path.splitext(L["path"])[0] + f"_t{k}.png"
        Image.fromarray((sub * 255).astype(np.uint8), "RGBA").save(fn)
        parts.append(dict(L, box=[L["box"][0] + p0, L["box"][1], p1 - p0, L["box"][3]], path=fn,
                          text=(L.get("text") or "").split(" ")[0] if k == 0 else
                          " ".join((L.get("text") or "").split(" ")[1:])))
    layers = res["layers"][:i] + parts + res["layers"][i + 1:]
    return dict(res, layers=_renumber(layers))


def _renumber(layers: list[dict]) -> list[dict]:
    """Đánh lại số từ trong từng dòng theo vị trí từ trái sang phải."""
    by = {}
    for L in layers:
        if L.get("kind") == "text":
            by.setdefault(L.get("line", 0), []).append(L)
    for ws in by.values():
        ws.sort(key=lambda z: z["box"][0])
        for k, z in enumerate(ws):
            z["word"] = k
    return layers


def save(res: dict) -> None:
    d = os.path.dirname(res["clean_bg"])
    with open(os.path.join(d, "bia.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
