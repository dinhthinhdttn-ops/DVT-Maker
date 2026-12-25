"""File đi kèm video: phụ đề .srt, danh sách nguồn, chữ đăng YouTube có mốc chương, ảnh bìa, gói CapCut."""
from __future__ import annotations

import os
import shutil

from PIL import Image, ImageDraw, ImageFilter

from .render.video import ffmpeg_bin, run


def ts(t: float, sep=",") -> str:
    t = max(0.0, t)
    h, r = divmod(int(t), 3600)
    m, s = divmod(r, 60)
    ms = int(round((t - int(t)) * 1000))
    if ms == 1000:
        s, ms = s + 1, 0
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def clock(t: float) -> str:
    t = int(t)
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def split_sub(text: str, maxc: int = 42) -> list[str]:
    """Câu dài cắt thành các dòng ≤ maxc ký tự, mỗi khối tối đa 2 dòng."""
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > maxc and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return ["\n".join(lines[i:i + 2]) for i in range(0, len(lines), 2)] or [""]


def srt(timeline: dict, path: str, offset: float = 0.0, end: float | None = None, shift: float = 0.0) -> str:
    """offset/end: chỉ lấy câu trong khoảng đó (Shorts), giờ tính từ offset. shift: dời mọi câu thêm chừng ấy giây
    (đoạn mở đầu của kênh gắn trước video)."""
    offset_ = offset - shift
    out, n = [], 0
    for s in timeline["sentences"]:
        if s["start"] < offset or (end is not None and s["end"] > end):
            continue
        blocks = split_sub(s["text"])
        dur = s["end"] - s["start"]
        total = sum(len(b) for b in blocks) or 1
        t = s["start"]
        for b in blocks:
            d = dur * len(b) / total
            n += 1
            out.append(f"{n}\n{ts(t - offset_)} --> {ts(t + d - offset_)}\n{b}\n")
            t += d
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(out))
    return path


def chapters(project, timeline: dict, min_len: float = 25.0) -> list[tuple[float, str]]:
    """Mốc chương YouTube: bắt đầu 0:00, mỗi chương ≥ 25 giây, đặt tên theo cảnh đầu của chương."""
    sents = timeline["sentences"]
    starts = []
    for i, sc in enumerate(project.scenes):
        ss = [s for s in sents if s["scene"] == i]
        if ss:
            starts.append((ss[0]["start"], sc.get("chapter") or sc.get("title") or f"Phần {i + 1}"))
    out: list[tuple[float, str]] = []
    for t, name in starts:
        if not out:
            out.append((0.0, name))
        elif t - out[-1][0] >= min_len and name != out[-1][1]:
            out.append((t, name))
    if len(out) >= 2 and timeline["duration"] - out[-1][0] < 12:
        out.pop()
    return out if len(out) >= 3 else []


def youtube_txt(project, timeline: dict, path: str) -> str:
    yt = project.data.get("youtube") or {}
    titles = yt.get("titles") or [project.title]
    lines = ["TIÊU ĐỀ (chọn một):"] + [f"- {t}" for t in titles] + ["", "MÔ TẢ:"]
    lines.append(yt.get("description") or project.data.get("summary", {}).get("one_line", "") or project.title)
    ch = chapters(project, timeline)
    shift = float((project.data.get("render_info") or {}).get("intro_dur") or 0.0)
    if ch and shift:
        ch = [(0.0, ch[0][1])] + [(t + shift, n) for t, n in ch[1:]]
    if ch:
        lines += ["", "Mục lục:"] + [f"{clock(t)} {n}" for t, n in ch]
    cr = project.credits()
    lines += ["", "Nguồn tham khảo:"]
    for src in project.data.get("sources", []):
        if src.get("url") and (src.get("used") or any(src["id"] in (s.get("sources") or [])
                                                       for s in project.sentences())):
            lines.append(f"- {src.get('outlet') or ''} {src.get('title', '')}: {src['url']}".replace("  ", " "))
    for sec in cr["sections"][1:]:
        if sec["lines"]:
            lines += ["", sec["head"] + ":"] + [f"- {x}" for x in sec["lines"]]
    if yt.get("tags"):
        lines += ["", "THẺ:", ", ".join(yt["tags"])]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def sources_txt(project, path: str) -> str:
    lines = [f"NGUỒN – {project.title}", ""]
    used = set()
    for s in project.sentences():
        used.update(s.get("sources") or [])
    for src in project.data.get("sources", []):
        mark = "đã dùng" if src["id"] in used else "chỉ đọc tham khảo"
        lines.append(f"[{src['id']}] {src.get('outlet') or src.get('domain') or src.get('kind', '')} – "
                     f"{src.get('title', '')} ({mark})")
        if src.get("url"):
            lines.append(f"    {src['url']}")
    lines += ["", "ẢNH:"]
    for sid, im in (project.data.get("images") or {}).items():
        if im.get("ai"):
            lines.append(f"- cảnh {sid}: ảnh minh hoạ do AI tạo")
        else:
            lines.append(f"- cảnh {sid}: {im.get('credit') or 'ảnh của anh'} {im.get('source_url') or ''}".rstrip())
    lines += ["", "CÂU CÓ NGUỒN:"]
    for s in project.sentences():
        lines.append(f"- [{', '.join(s.get('sources') or []) or 'chưa có nguồn'}] {s['display']}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def _font(px: int):
    from .render.props import font
    return font("sansb", px)


def thumbnail(project, cfg: dict, out: str, frame_path: str | None = None) -> str:
    """Ảnh bìa 1280×720: khung hình đẹp nhất của cảnh kịch tính + chữ lớn viền đen, nhãn đỏ."""
    from .render.factory import make_renderer
    pl = project.render_plan(cfg)
    if frame_path and os.path.exists(frame_path):
        bg = Image.open(frame_path).convert("RGB").resize((1280, 720))
    else:
        idx = next((i for i, sc in enumerate(project.scenes) if sc.get("hit")), min(1, len(project.scenes) - 1))
        pl["subtitles"] = False
        pl["brand"] = dict(pl.get("brand") or {}, logo="")
        for sc in pl["scenes"]:
            sc["hit"] = False
        r = make_renderer(pl, "16x9", scale=2 / 3, cache_dir=project.sub("cache", "tex"))
        g = r.groups[max(0, idx)]
        t = g["start"] + min(2.5, max(0.5, (g["end"] - g["start"]) * 0.6))
        bg = Image.fromarray(r.frame(t))
    bg = bg.filter(ImageFilter.UnsharpMask(2, 80, 2))
    d = ImageDraw.Draw(bg, "RGBA")
    for y in range(380, 720, 4):
        a = int(210 * min(1.0, (y - 380) / 260) ** 1.4)
        d.rectangle([0, y, 1280, y + 4], fill=(0, 0, 0, a))
    text = ((project.data.get("youtube") or {}).get("thumb_text") or project.title).upper()
    words, lines, cur = text.split(), [], ""
    f = _font(84)
    for w in words:
        test = (cur + " " + w).strip()
        if d.textlength(test, font=f) > 1180 and cur:
            lines.append(cur)
            cur = w
        else:
            cur = test
    lines.append(cur)
    lines = lines[:2]
    y = 690 - 96 * len(lines)
    for ln in lines:
        d.text((52, y), ln, font=f, fill=(255, 255, 255), stroke_width=6, stroke_fill=(0, 0, 0))
        y += 96
    tag = "VỤ ÁN" if project.data.get("mode") == "case" else "PHÂN TÍCH"
    ft = _font(40)
    tw = d.textlength(tag, font=ft)
    d.rectangle([40, 40, 40 + tw + 40, 104], fill=(215, 38, 61, 235))
    d.text((60, 46), tag, font=ft, fill=(255, 255, 255))
    bg.save(out, quality=92)
    return out


def _need_voice(project) -> None:
    if not (project.data.get("voice") or {}).get("timeline"):
        raise RuntimeError("Chưa có giọng đọc. Anh đọc giọng ở trang Giọng đọc trước, rồi mới xuất phụ đề, "
                           "nguồn và gói CapCut.")


def export_all(project, cfg: dict, out_dir: str, log=print) -> dict:
    _need_voice(project)
    tl = project.render_plan(cfg)["timeline"]
    base = os.path.join(out_dir, "")
    shift = float((project.data.get("render_info") or {}).get("intro_dur") or 0.0)
    res = {"srt": srt(tl, base + "phu_de.srt", shift=shift), "sources": sources_txt(project, base + "nguon.txt"),
           "youtube": youtube_txt(project, tl, base + "dang_youtube.txt")}
    try:
        res["thumb"] = thumbnail(project, cfg, base + "anh_bia.jpg")
    except Exception as e:  # noqa: BLE001
        log(f"Không làm được ảnh bìa: {e}")
    if project.data["outputs"].get("shorts"):
        sa, sb = project.data.get("shorts_range") or (0, 60)
        srt(tl, base + "phu_de_shorts.srt", sa, sb)
    project.data["outputs"].update({k: v for k, v in res.items()})
    project.save()
    log("Đã xuất phụ đề, nguồn, chữ đăng YouTube và ảnh bìa.")
    return res


def capcut(project, cfg: dict, out_dir: str, steps=None) -> str:
    """Gói để sửa tiếp trong CapCut: giọng đọc, nhạc nền riêng, phụ đề, ảnh, từng cảnh cắt sẵn từ video."""
    _need_voice(project)
    d = os.path.join(out_dir, "CapCut")
    os.makedirs(d, exist_ok=True)
    tl = project.render_plan(cfg)["timeline"]
    shutil.copy2(os.path.join(project.sub("voice"), "voice.wav"), os.path.join(d, "01_giong_doc.wav"))
    srt(tl, os.path.join(d, "02_phu_de.srt"))
    if steps is not None:
        from .audio import mix as AM
        from .render.factory import make_renderer
        pl = project.render_plan(cfg)
        ap = make_renderer(pl, "16x9", scale=0.25, cache_dir=project.sub("cache", "tex")).audio_plan()
        silent = os.path.join(project.sub("work"), "silence.wav")
        import numpy as np
        import soundfile as sf
        sf.write(silent, np.zeros(int(ap["duration"] * 48000), dtype=np.float32), 48000)
        from .pipeline import default_mood
        AM.mix(silent, ap, os.path.join(d, "03_nhac_va_tieng_dong.wav"),
               mood=project.data.get("music_mood") or default_mood(project), music_volume=1.0, clean=False,
               lufs=-20)
    imgs = os.path.join(d, "anh")
    os.makedirs(imgs, exist_ok=True)
    for sid, im in (project.data.get("images") or {}).items():
        if im.get("path") and os.path.exists(im["path"]):
            shutil.copy2(im["path"], os.path.join(imgs, f"canh_{sid}{os.path.splitext(im['path'])[1]}"))
    for i, sc in enumerate(project.scenes):          # Video thuyết minh: mọi ảnh, video của từng cảnh
        for k, sh_ in enumerate(sc.get("shots") or []):
            src = project.asset_path(sh_.get("src")) if hasattr(project, "asset_path") else None
            if src and os.path.exists(src):
                shutil.copy2(src, os.path.join(imgs, f"canh_{i + 1:02d}_{k + 1}{os.path.splitext(src)[1]}"))
    video = project.data["outputs"].get("video_16x9")
    if video and os.path.exists(video):
        clips = os.path.join(d, "canh")
        os.makedirs(clips, exist_ok=True)
        from .render.factory import scene_ranges_sec
        pl = project.render_plan(cfg)
        times = scene_ranges_sec(pl)
        sh = float((project.data.get("render_info") or {}).get("intro_dur") or 0.0)
        for i, (a, b) in enumerate(times):
            a0 = 0.0 if i == 0 else a + sh
            b0 = times[i + 1][0] + sh if i + 1 < len(times) else None
            args = [ffmpeg_bin(), "-y", "-loglevel", "error", "-ss", f"{a0:.3f}", "-i", video]
            if b0:
                args += ["-t", f"{b0 - a0:.3f}"]
            from .render.video import rate_cap
            args += ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", *rate_cap(1920, 1080, 30),
                     os.path.join(clips, f"canh_{i + 1:02d}.mp4")]
            run(args)
    with open(os.path.join(d, "doc_truoc.txt"), "w", encoding="utf-8") as f:
        f.write("Kéo 01_giong_doc.wav và 03_nhac_va_tieng_dong.wav vào hai rãnh âm thanh, "
                "kéo các file trong thư mục canh vào rãnh hình theo thứ tự số, rồi nhập 02_phu_de.srt.\n")
    project.data["outputs"]["capcut"] = d
    project.save()
    return d
