"""Một dự án video: chủ đề, nguồn, kịch bản, giọng, ảnh, kết quả. Lưu thành project.json trong thư mục riêng."""
from __future__ import annotations

import copy
import json
import os
import re
import time
import unicodedata
import uuid

from .. import paths

STAGES = ["topic", "research", "script", "voice", "images", "draft", "render", "done"]
STAGE_LABELS = {"topic": "Chủ đề", "research": "Tìm nguồn", "script": "Kịch bản", "voice": "Giọng đọc",
                "images": "Ảnh", "draft": "Bản nháp", "render": "Dựng video", "done": "Xong"}


def slug(s: str, n: int = 40) -> str:
    s = unicodedata.normalize("NFD", s or "").replace("đ", "d").replace("Đ", "D")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:n].strip("-") or "video"


def new_sentence(display: str, spoken: str = "", sources=None, keywords=None) -> dict:
    return {"display": display, "spoken": spoken or display, "sources": list(sources or []),
            "keywords": list(keywords or []), "edited": False}


class Project:
    def __init__(self, folder: str, data: dict):
        self.folder = folder
        self.data = data
        self._undo: list[str] = []
        self._redo: list[str] = []

    # ------------------------------------------------------------ tạo / mở / lưu
    @classmethod
    def create(cls, title: str, mode: str = "case", root: str | None = None, engine: str = "desk") -> "Project":
        root = root or paths.projects_dir()
        pid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
        folder = os.path.join(root, pid + "-" + slug(title, 30))
        os.makedirs(folder, exist_ok=True)
        data = {
            "id": pid, "version": 1, "created": time.time(), "updated": time.time(),
            "title": title, "mode": mode, "topic": title, "engine": engine,
            "minutes": 5, "template": "", "tone": "night_lamp",
            "inputs": {"links": [], "files": [], "notes": ""},
            "sources": [], "summary": {}, "script": None,
            "voice": {"mode": "tts", "file": "", "timeline": None, "items": {}, "flags": []},
            "images": {}, "outputs": {}, "report": [], "stage": "topic", "status": "",
            "youtube": {}, "log": [],
        }
        p = cls(folder, data)
        p.save()
        return p

    @classmethod
    def open(cls, folder: str) -> "Project":
        with open(os.path.join(folder, "project.json"), encoding="utf-8") as f:
            data = json.load(f)
        return cls(folder, data)

    @staticmethod
    def list_all(root: str | None = None) -> list[dict]:
        root = root or paths.projects_dir()
        out = []
        if not os.path.isdir(root):
            return out
        for name in os.listdir(root):
            pj = os.path.join(root, name, "project.json")
            if os.path.exists(pj):
                try:
                    d = json.load(open(pj, encoding="utf-8"))
                    out.append({"folder": os.path.join(root, name), "title": d.get("title", name),
                                "mode": d.get("mode"), "engine": d.get("engine", "desk"), "kind": d.get("kind", ""),
                                "stage": d.get("stage"), "updated": d.get("updated", 0),
                                "thumb": d.get("outputs", {}).get("thumb") or next(
                                    (v.get("thumb") for v in (d.get("previews", {}).get("16x9") or {}).values()
                                     if v.get("thumb")), ""),
                                "video": d.get("outputs", {}).get("video_16x9") or d.get("outputs", {}).get("draft")})
                except Exception:  # noqa: BLE001
                    continue
        out.sort(key=lambda x: -x["updated"])
        return out

    def save(self) -> None:
        self.data["updated"] = time.time()
        tmp = os.path.join(self.folder, "project.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, os.path.join(self.folder, "project.json"))

    # ------------------------------------------------------------ hoàn tác cho kịch bản
    def snapshot(self) -> None:
        self._undo.append(json.dumps(self.data.get("script"), ensure_ascii=False))
        self._undo = self._undo[-40:]
        self._redo.clear()

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(json.dumps(self.data.get("script"), ensure_ascii=False))
        self.data["script"] = json.loads(self._undo.pop())
        self.save()
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(json.dumps(self.data.get("script"), ensure_ascii=False))
        self.data["script"] = json.loads(self._redo.pop())
        self.save()
        return True

    # ------------------------------------------------------------ đường dẫn
    def sub(self, *parts) -> str:
        p = os.path.join(self.folder, *parts)
        os.makedirs(p, exist_ok=True)
        return p

    @property
    def engine(self) -> str:
        """desk: Điều tra và phân tích (bàn hồ sơ). media: Video thuyết minh. Dự án cũ không có trường này là desk."""
        return "media" if self.data.get("engine") == "media" else "desk"

    def asset_path(self, ref: str | None) -> str | None:
        """Đường dẫn tệp của một tư liệu theo mã (Video thuyết minh)."""
        if not ref:
            return None
        it = (self.data.get("media") or {}).get("items", {}).get(str(ref))
        if it:
            return it.get("path")
        return ref if os.path.exists(str(ref)) else None

    @property
    def title(self) -> str:
        return self.data.get("title", "")

    @property
    def scenes(self) -> list[dict]:
        sc = self.data.get("script") or {}
        return sc.get("scenes", [])

    def stage_at_least(self, st: str) -> bool:
        return STAGES.index(self.data.get("stage", "topic")) >= STAGES.index(st)

    def set_stage(self, st: str) -> None:
        if STAGES.index(st) > STAGES.index(self.data.get("stage", "topic")):
            self.data["stage"] = st

    def log(self, msg: str) -> None:
        self.data.setdefault("log", []).append([time.time(), msg])
        self.data["log"] = self.data["log"][-300:]

    # ------------------------------------------------------------ câu đọc
    def sentences(self) -> list[dict]:
        """Mọi câu theo thứ tự: {scene, k, display, spoken, keywords, sources, id}."""
        out = []
        for i, sc in enumerate(self.scenes):
            for k, s in enumerate(sc.get("say", [])):
                if isinstance(s, str):
                    s = new_sentence(s)
                    sc["say"][k] = s
                out.append({"scene": i, "k": k, "display": s["display"], "spoken": s.get("spoken") or s["display"],
                            "keywords": s.get("keywords", []), "sources": s.get("sources", []),
                            "id": s.get("id") or f"{sc.get('id', i)}-{k}", "voice": s.get("voice", ""),
                            "scene_voice": sc.get("voice", "")})
        return out

    def source(self, sid: str) -> dict | None:
        for s in self.data.get("sources", []):
            if s.get("id") == sid:
                return s
        return None

    # ------------------------------------------------------------ ảnh
    def image_for(self, scene_id: str) -> dict | None:
        return self.data.get("images", {}).get(str(scene_id))

    def set_image(self, scene_id: str, path: str, credit: str = "", source_url: str = "", ai: bool = False,
                  prompt: str = "") -> None:
        self.data.setdefault("images", {})[str(scene_id)] = {
            "path": path, "credit": credit, "source_url": source_url, "ai": ai, "prompt": prompt}

    # ------------------------------------------------------------ kế hoạch dựng
    def credits(self) -> dict:
        used = set()
        for s in self.sentences():
            used.update(s.get("sources") or [])
        info = []
        for src in self.data.get("sources", []):
            if src.get("id") in used or src.get("used"):
                parts = [src.get("outlet") or src.get("domain") or "", src.get("title", "")]
                if src.get("date"):
                    parts.append(src["date"])
                info.append(" – ".join(p for p in parts if p))
        pics, ai = [], False
        for key, im in (self.data.get("images") or {}).items():
            if im.get("ai"):
                ai = True
            elif im.get("credit"):
                pics.append(im["credit"])
        if ai:
            pics.append("Ảnh minh hoạ do AI tạo, không phải ảnh thật")
        nums = []
        for sc in self.scenes:
            for p in [sc.get("main") or {}] + list(sc.get("extras") or []):
                if p.get("source") and p.get("type") in ("chart", "table", "compare", "map", "timeline"):
                    nums.append(p["source"])
        return {"title": "Nguồn tham khảo", "sections": [
            {"head": "Nguồn thông tin", "lines": dedupe(info)},
            {"head": "Nguồn ảnh", "lines": dedupe(pics)},
            {"head": "Nguồn số liệu", "lines": dedupe(nums)}],
            "footer": "Nội dung tổng hợp từ các nguồn công khai."}

    def render_plan(self, cfg: dict, timeline: dict | None = None, brand: dict | None = None) -> dict:
        if self.engine == "media":
            from .media_plan import media_render_plan
            return media_render_plan(self, cfg, timeline, brand)
        tl = copy.deepcopy(timeline or self.data["voice"]["timeline"])
        sents = self.sentences()
        for s, src in zip(tl["sentences"], sents):
            s["text"] = src["display"]
            s["keywords"] = src["keywords"]
        scenes = []
        for i, sc in enumerate(self.scenes):
            d = copy.deepcopy(sc)
            im = self.image_for(sc.get("id", i))
            if im and im.get("path") and os.path.exists(im["path"]):
                d["image"] = im["path"]
            d["tone"] = sc.get("tone") or self.data.get("tone") or "night_lamp"
            scenes.append(d)
        v = cfg.get("video", {})
        return {"scenes": scenes, "timeline": tl, "fps": int(v.get("fps", 30)),
                "seed": int(self.data.get("seed", 7)), "tone": self.data.get("tone", "night_lamp"),
                "subtitles": bool(v.get("subtitles", True)), "credits": self.credits(), "credits_dur": 9.0,
                "brand": brand or cfg.get("brand", {})}


def dedupe(xs):
    seen, out = set(), []
    for x in xs:
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out
