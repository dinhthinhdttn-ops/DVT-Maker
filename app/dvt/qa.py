"""Kiểm tra trước khi xuất: câu thiếu nguồn, ảnh thiếu ghi công, từ dễ bị hạn chế quảng cáo, chữ tràn,
cảnh quá dài/ngắn, câu Whisper nghe khác, từ chưa có cách đọc, độ dài so với mục tiêu."""
from __future__ import annotations

import re

from .story import ai

# Từ dễ làm YouTube hạn chế quảng cáo, kèm gợi ý nói nhẹ hơn
AD_WORDS = {
    "giết": "sát hại / tước đoạt mạng sống", "chém": "tấn công", "đâm": "tấn công bằng hung khí",
    "máu me": "hiện trường", "máu": "dấu vết", "xác chết": "thi thể", "cái xác": "thi thể",
    "tự tử": "tự tìm đến cái chết (nên tránh, kèm số đường dây hỗ trợ)", "tự sát": "qua đời",
    "ma tuý": "chất cấm", "ma túy": "chất cấm", "heroin": "chất cấm", "hiếp dâm": "xâm hại",
    "cưỡng hiếp": "xâm hại", "phân xác": "phi tang", "chặt xác": "phi tang", "khủng bố": "tấn công",
    "súng": "vũ khí", "bom": "chất nổ",
}
NUM_RE = re.compile(r"\d")


def check(project, cfg: dict) -> list[dict]:
    """Trả về danh sách {level: error|warn|info, scene, k, text, fix}."""
    out: list[dict] = []
    mode = project.data.get("mode", "case")
    sents = project.sentences()
    for s in sents:
        if not s.get("sources"):
            lvl = "error" if (NUM_RE.search(s["display"]) or mode == "case") else "warn"
            if s["k"] == 0 and s["scene"] == 0 and not NUM_RE.search(s["display"]):
                lvl = "info"
            out.append({"level": lvl, "scene": s["scene"], "k": s["k"],
                        "text": f"Câu chưa có nguồn: “{s['display'][:80]}”", "fix": "Gắn nguồn hoặc sửa câu"})
        low = s["display"].lower()
        for w, alt in AD_WORDS.items():
            if re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", low):
                out.append({"level": "warn", "scene": s["scene"], "k": s["k"],
                            "text": f"Từ “{w}” dễ bị hạn chế quảng cáo", "fix": f"Thay bằng: {alt}"})
                break
        if len(s["display"]) > 220:
            out.append({"level": "warn", "scene": s["scene"], "k": s["k"],
                        "text": "Câu quá dài cho phụ đề (trên 220 ký tự)", "fix": "Tách làm hai câu"})
    for f in ai.foreign_report(project):
        out.append({"level": "warn", "scene": f["scene"], "k": f["k"],
                    "text": "Có từ chưa phải âm tiếng Việt: " + ", ".join(f["words"][:5]),
                    "fix": "Thêm cách đọc vào Từ điển đọc"})
    for i, sc in enumerate(project.scenes):
        sid = sc.get("id", str(i))
        im = project.image_for(sid)
        if im and not im.get("ai") and not im.get("credit"):
            out.append({"level": "warn", "scene": i, "k": None, "text": "Ảnh của cảnh chưa ghi nguồn",
                        "fix": "Ghi nguồn ảnh ở trang Ảnh"})
        real = bool(im) and not im.get("ai")
        from .story import styles as S
        for w in S.photo_warnings(im.get("credit", "") if real else "", im.get("source_url", "") if real else "",
                                  sc.get("image_need", "") if im else "", ""):
            out.append({"level": "warn", "scene": i, "k": None, "text": f"Cảnh {i + 1}: " + w.split(". ")[0],
                        "fix": "Đổi sang ảnh tự chụp, ảnh có giấy phép hoặc ảnh minh hoạ"})
        for p in [sc.get("main") or {}] + list(sc.get("extras") or []):
            if p.get("type") in ("chart", "table", "compare", "map") and not p.get("source"):
                out.append({"level": "warn", "scene": i, "k": None,
                            "text": f"Biểu đồ/bảng ở cảnh {i + 1} chưa ghi nguồn số liệu", "fix": "Ghi nguồn số liệu"})
            for line in (p.get("lines") or []) + [p.get("title") or ""]:
                if isinstance(line, str) and len(line) > 90:
                    out.append({"level": "info", "scene": i, "k": None,
                                "text": "Chữ trên đạo cụ dài, có thể bị cắt", "fix": "Rút ngắn dòng chữ"})
                    break
    tl = project.data["voice"].get("timeline")
    if tl:
        for b in project.data["voice"].get("flags") or []:
            ix = b.get("index", -1)
            k = sents[ix]["k"] if 0 <= ix < len(sents) else None
            out.append({"level": "error", "scene": b.get("scene"), "k": k, "kind": "voice",
                        "text": f"Whisper nghe khác lời: “{b.get('heard', '')[:60]}”", "fix": "Nghe lại, đọc lại câu"})
        from .render.scene import scene_times
        times = scene_times(project.scenes, tl["sentences"], tl["duration"])
        for i, (a, b, _) in enumerate(times):
            d = b - a
            if d > 28:
                out.append({"level": "info", "scene": i, "k": None,
                            "text": f"Cảnh {i + 1} dài {d:.0f} giây, người xem dễ chán", "fix": "Tách cảnh"})
            elif d < 2.2:
                out.append({"level": "info", "scene": i, "k": None,
                            "text": f"Cảnh {i + 1} chỉ {d:.1f} giây", "fix": "Gộp với cảnh bên cạnh"})
        target = float(project.data.get("minutes", 5)) * 60
        if abs(tl["duration"] - target) > target * 0.25:
            out.append({"level": "info", "scene": None, "k": None,
                        "text": f"Độ dài {tl['duration'] / 60:.1f} phút, mục tiêu {target / 60:.0f} phút",
                        "fix": "Thêm hoặc bớt cảnh"})
    target_lufs = float(cfg.get("video", {}).get("lufs", -14.0))
    for k, v in (project.data.get("render_info") or {}).items():
        if k.startswith("lufs_") and isinstance(v, (int, float)) and abs(v - target_lufs) > 1.5:
            out.append({"level": "warn", "scene": None, "k": None,
                        "text": f"Âm lượng bản {k[5:].replace('x', ':')} là {v:.1f} LUFS, chuẩn YouTube {target_lufs:g} LUFS",
                        "fix": "Dựng lại bản đẹp, hoặc chỉnh mức to nhỏ của nhạc nền"})
    if mode == "case" and not (project.data.get("script") or {}).get("warning"):
        out.append({"level": "info", "scene": None, "k": None,
                    "text": "Chưa có dòng nhắc vụ việc còn đang điều tra hay đã xử", "fix": "Thêm dòng nhắc ở đầu"})
    order = {"error": 0, "warn": 1, "info": 2}
    out.sort(key=lambda x: (order[x["level"]], x["scene"] if x["scene"] is not None else -1))
    return out


def summary(items: list[dict]) -> str:
    e = sum(1 for x in items if x["level"] == "error")
    w = sum(1 for x in items if x["level"] == "warn")
    if not e and not w:
        return "Không thấy lỗi nào."
    return f"{e} lỗi cần sửa, {w} điều nên xem lại."
