"""Các bước làm một video: tìm nguồn, viết kịch bản, đọc giọng, ảnh, bản nháp, dựng bản đẹp, xuất file.
Mỗi bước gọi riêng được từ giao diện (anh duyệt giữa các bước), hoặc chạy nối tiếp tới bản nháp."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from dataclasses import dataclass
from typing import Callable, Optional

from . import config as C
from . import paths, secure
from .audio import mix as AM
from .audio import voice as AV
from .engines import models as M
from .engines import runtime as RT
from .engines.runner import run_worker
from .gemini.client import Gemini
from .gemini.limiter import RateLimiter
from .render import chunk
from .render.video import add_bookends, concat_and_mux, ffmpeg_bin, fix_loudness, grab_frame, run
from .story import ai
from .story import styles as S
from .story.project import Project
from .text import normalize
from .pipeline_media import MediaMixin


class Stopped(Exception):
    pass


@dataclass
class Hooks:
    progress: Callable[[str, float, str], None] = lambda stage, frac, text: None
    log: Callable[[str], None] = lambda m: None
    cancelled: Callable[[], bool] = lambda: False
    event: Callable[[str, dict], None] = lambda kind, data: None


STEP_LABELS = {"research": "Tìm và đọc nguồn", "script": "Viết kịch bản", "voice": "Đọc giọng",
               "images": "Ảnh cho cảnh", "draft": "Dựng bản nháp", "render": "Dựng bản đẹp", "export": "Xuất file"}
IMG_SAFE = (", documentary illustration, cinematic, moody lighting, no text, no faces, no people's faces, "
            "faceless, from behind or silhouette")
IMG_NEG = "face, faces, portrait, close-up of person, text, watermark, logo, gore, blood"


def pick_default_model(models: list[dict]) -> str:
    """Model Flash ổn định mới nhất (bản thử nghiệm thường có hạn mức miễn phí rất nhỏ)."""
    import re
    ids = [m["id"] for m in models]
    bad = ("lite", "image", "tts", "live", "audio", "embedding", "thinking-exp", "aqa", "learnlm", "gemma",
           "robotics", "computer")
    good = [i for i in ids if i.startswith("gemini") and "flash" in i and not any(b in i for b in bad)]
    if not good:
        good = [i for i in ids if i.startswith("gemini") and not any(b in i for b in bad)]

    def ver(i: str):
        m = re.search(r"gemini-(\d+(?:\.\d+)?)", i)
        return (0 if ("preview" in i or "exp" in i) else 1, float(m.group(1)) if m else 0, -len(i))
    good.sort(key=ver, reverse=True)
    return good[0] if good else "gemini-2.5-flash"


def sha(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:16]


class Steps(MediaMixin):
    def __init__(self, project: Project, cfg: Optional[dict] = None, hooks: Optional[Hooks] = None):
        self.p = project
        self.cfg = cfg or C.load()
        self.h = hooks or Hooks()
        self._gem: Optional[Gemini] = None
        S.register_custom_mixes(self.cfg)

    # ------------------------------------------------------------ chung
    def stop_check(self):
        if self.h.cancelled():
            raise Stopped()

    def log(self, m: str):
        self.p.log(m)
        self.h.log(m)

    def prog(self, stage, frac, text=""):
        self.h.progress(stage, max(0.0, min(1.0, frac)), text)

    def use_gateway(self) -> bool:
        return self.cfg["gemini"].get("provider") == "gateway"

    def gem(self) -> Gemini:
        if self._gem is None and self.use_gateway():
            from .gemini.gateway import GatewayGemini
            gw = self.cfg.get("gateway") or {}
            key = secure.decrypt(gw.get("key_enc", "")) if gw.get("key_enc") else ""
            if not gw.get("url") or not key:
                raise RuntimeError("Chưa cài AI Gateway. Anh vào Cài đặt, thẻ AI, nhập địa chỉ cổng và khoá gw.")
            self._gem = GatewayGemini(gw["url"], key, log=self.log, cancelled=self.h.cancelled)
        if self._gem is None:
            g = self.cfg["gemini"]
            key = secure.decrypt(g.get("key_enc", "")) if g.get("key_enc") else os.environ.get("GEMINI_API_KEY", "")
            if not key:
                raise RuntimeError("Chưa có khoá Gemini. Anh vào Cài đặt, thẻ AI, để dán khoá hoặc chọn AI Gateway.")
            lim = RateLimiter(os.path.join(paths.data_root(), "gemini_usage.json"), int(g.get("rpm", 10)),
                              int(g.get("rpd", 250)))
            self._gem = Gemini(key, lim, int(g.get("retries", 5)), float(g.get("backoff", 5)), log=self.log,
                               cancelled=self.h.cancelled)
        return self._gem

    def model(self, kind="write") -> str:
        if self.use_gateway():
            # cổng không tự đổi model: dùng model anh chọn, để trống là model mặc định của cổng
            self.gem().fallbacks = []
            return (self.cfg.get("gateway") or {}).get("model", "") or ""
        g = self.cfg["gemini"]
        m = g.get("model_" + kind) or g.get("model_write")
        models = g.get("models") or []
        if not m:
            if not models:
                try:
                    models = self.gem().list_models()
                    g["models"] = models
                except Exception:  # noqa: BLE001
                    models = []
            m = pick_default_model(models)
        gem = self.gem()
        if not gem.fallbacks:
            rest = [x for x in models if x.get("id") != m]
            out = []
            for _ in range(2):
                pk = pick_default_model(rest) if rest else ""
                if not pk or pk == m:
                    break
                out.append(pk)
                rest = [x for x in rest if x.get("id") != pk]
            if "gemini-2.5-flash" not in out and m != "gemini-2.5-flash":
                out.append("gemini-2.5-flash")
            gem.fallbacks = out[:2]
        return m

    def threads(self) -> int:
        return int(self.cfg.get("image", {}).get("threads") or 0) or M.cpu_threads()

    def domains(self) -> list[str]:
        return list(S.DEFAULT_DOMAINS) + [d.strip().lower() for d in self.cfg["content"].get("domains", []) if d.strip()]

    # ------------------------------------------------------------ 1. nguồn
    def research(self) -> dict:
        self.prog("research", 0.02, "Đọc link và file của anh")
        errs = ai.load_inputs(self.p, self.log, self.h.cancelled)
        self.prog("research", 0.25, "Tìm báo chính thống")
        if self.p.data.get("search", self.cfg["gemini"].get("search", True)) and self.p.data.get("topic"):
            try:
                errs += ai.research(self.gem(), self.model("fast"), self.p, self.domains(), self.log,
                                    self.h.cancelled)
            except InterruptedError:
                raise Stopped()
            except Exception as e:  # noqa: BLE001
                errs.append(f"Không tìm được nguồn bằng Google: {e}")
        self.stop_check()
        if not self.p.data.get("sources"):
            self.p.data["report"] = errs
            self.p.save()
            raise RuntimeError("Chưa có nguồn nào dùng được. Anh dán thêm link bài báo hoặc thêm file.\n"
                               + "\n".join(errs[:6]))
        self.prog("research", 0.7, "Tóm tắt các nguồn")
        gem = self.gem()
        gem.on_text = self._live_writing("research")
        try:
            ai.summarize(gem, self.model("fast"), self.p, self.log)
        finally:
            gem.on_text = None
        self.p.data["report"] = errs
        self.p.set_stage("research")
        self.p.save()
        self.prog("research", 1.0, "Xong")
        self.h.event("research", {})
        return {"errors": errs}

    # ------------------------------------------------------------ 2. kịch bản
    def _live_writing(self, stage: str, expect_scenes: int = 0):
        """Gemini trả chữ dần: báo từng đoạn cho giao diện hiện chữ đang viết."""
        def on_text(t: str):
            n = t.count('"say"')
            if expect_scenes:
                self.prog(stage, min(0.95, 0.05 + 0.9 * n / max(1, expect_scenes)),
                          f"Gemini đang viết cảnh {max(1, n)}/{expect_scenes}")
            self.h.event("writing", {"stage": stage, "text": t})
        return on_text

    def script(self) -> dict:
        self.prog("script", 0.05, "Gemini đang viết")
        self.p.snapshot()
        gem = self.gem()
        gem.on_text = self._live_writing("script", ai.scene_count(float(self.p.data.get("minutes", 5))))
        try:
            sc = ai.write_script(gem, self.model("write"), self.p, self.cfg, self.log)
        finally:
            gem.on_text = None
        self.p.set_stage("script")
        self.p.data["voice"]["timeline"] = None
        self.p.save()
        self.prog("script", 1.0, f"{len(sc['scenes'])} cảnh")
        self.h.event("script", {})
        return sc

    def rewrite_scene(self, idx: int, note: str = "") -> dict:
        gem = self.gem()
        gem.on_text = self._live_writing("script")
        try:
            new = ai.rewrite_scene(gem, self.model("write"), self.p, idx, note, self.cfg)
        finally:
            gem.on_text = None
        self.p.snapshot()
        self.p.scenes[idx] = new
        self.p.save()
        return new

    def youtube(self) -> dict:
        return ai.youtube_text(self.gem(), self.model("fast"), self.p)

    # ------------------------------------------------------------ 3. giọng
    def voice_key(self, spoken: str, voice: str = "") -> str:
        t = self.cfg["tts"]
        v = voice or t.get("voice", "")
        return sha(spoken, v, "" if voice else t.get("ref_audio", ""), t.get("speed", 1.0), "v1")

    def ensure_model(self, key: str, stage: str):
        m = M.BY_KEY[key]
        pack = RT.PACK_OF_KIND[m.kind]
        if not RT.pack_ready(pack):
            self.log(f"Cài {RT.PACKS[pack]['label']} (lần đầu)…")
            RT.ensure([pack], progress=lambda lbl, f: self.prog(stage, f * 0.5, f"Cài {lbl}"), log=lambda m: None,
                      cancelled=self.h.cancelled)
        if not M.is_installed(key):
            self.log(f"Tải mô hình {m.label} (lần đầu, khoảng {m.size_mb} MB)…")
            self.prog(stage, 0.5, f"Tải {m.label}")
            run_worker("download_worker.py", {"sources": [list(s) for s in m.sources()],
                                              "dest": None if m.cache else M.model_dir(key)},
                       pack=pack, log=self.log, cancelled=self.h.cancelled)
            M.mark_installed(key)

    def whisper_ready(self) -> bool:
        return M.is_installed("whisper_small") and RT.pack_ready("whisper")

    def voice(self, only: Optional[list[int]] = None) -> dict:
        """Đọc từng câu bằng VieNeu (chỉ câu mới hoặc đã sửa), ghép, rồi Whisper nghe lại."""
        v = self.p.data["voice"]
        sents = self.p.sentences()
        if not sents:
            raise RuntimeError("Chưa có kịch bản.")
        if v.get("mode") == "import" and v.get("file"):
            if v.get("srt") and os.path.exists(v["srt"]):
                return self.import_srt(v["file"], v["srt"])
            return self.import_voice(v["file"])
        norm = normalize.Normalizer(self.cfg.get("user_dict") or {},
                                    "ngàn" if self.cfg["content"].get("number_style") == "ngan" else "nghìn")
        vdir = self.p.sub("voice")
        t = self.cfg["tts"]
        todo, parts, said = [], [], []
        for i, s in enumerate(sents):
            spoken = norm.spoken(s["spoken"])
            said.append(spoken)
            own = s.get("voice") or s.get("scene_voice") or ""     # giọng riêng của câu hoặc của cảnh
            key = self.voice_key(spoken, own)
            out = os.path.join(vdir, f"{key}.wav")
            if not os.path.exists(out) or (only is not None and i in only):
                v.setdefault("heard", {}).pop(key, None)      # đọc lại: Whisper nghe lại câu này
                it = {"id": str(i), "text": spoken, "out": out}
                vv = own or t.get("voice", "")
                if vv.startswith("clone:"):
                    ref = os.path.join(paths.voices_dir(), vv[6:], "sample.wav")
                    it["ref_audio"] = ref
                elif t.get("ref_audio") and not own:
                    it["ref_audio"] = t["ref_audio"]
                elif vv:
                    it["voice"] = vv
                todo.append(it)
            parts.append({"scene": s["scene"], "text": s["display"], "wav": out, "keywords": s["keywords"],
                          "id": s["id"], "pause": float(self.p.scenes[s["scene"]]["say"][s["k"]].get("pause", 0))})
        if todo:
            self.ensure_model("vieneu_turbo", "voice")
            done = [0]

            def ev(e):
                if e.get("type") == "item":
                    done[0] += 1
                    self.prog("voice", 0.1 + 0.75 * done[0] / len(todo), f"Đang đọc câu {done[0]}/{len(todo)}")
                    self.h.event("sentence", {"index": int(e["id"]), "out": e.get("out")})
            self.prog("voice", 0.1, f"Đang đọc câu 0/{len(todo)}")
            run_worker("tts_worker.py", {"precision": t.get("precision", "fp32"), "speed": float(t.get("speed", 1.0)),
                                         "items": todo}, threads=int(t.get("threads") or 0) or self.threads(),
                       on_event=ev, log=self.log, cancelled=self.h.cancelled, pack="tts")
        self.stop_check()
        self.prog("voice", 0.88, "Ghép giọng đọc")
        tl = AV.assemble(parts, os.path.join(vdir, "voice.wav"))
        v["timeline"] = tl
        v["file"] = ""
        self.recheck(tl, said)
        self.p.set_stage("voice")
        self.p.save()
        self.prog("voice", 1.0, "Xong")
        self.h.event("voice", {})
        return tl

    def import_voice(self, src: str) -> dict:
        sents = [{"scene": s["scene"], "text": s["display"], "keywords": s["keywords"], "id": s["id"]}
                 for s in self.p.sentences()]
        words = None
        if self.cfg["whisper"].get("enabled", True):
            try:
                self.ensure_model("whisper_small", "voice")
                self.prog("voice", 0.4, "Whisper đang nghe tệp giọng")
                wav = os.path.join(self.p.sub("voice"), "import16.wav")
                run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", "16000", wav])
                got = run_worker("whisper_worker.py", {"model": M.model_dir("whisper_small"), "lang": "vi",
                                                       "items": [{"id": "all", "audio": wav}]},
                                 threads=self.threads(), log=self.log, cancelled=self.h.cancelled, pack="whisper")
                words = (got[0].get("words") if got else None) or None
            except Exception as e:  # noqa: BLE001
                self.log(f"Không dùng được Whisper, chia câu theo khoảng lặng ({e})")
        self.prog("voice", 0.8, "Khớp câu với giọng")
        tl = AV.import_voice(src, sents, os.path.join(self.p.sub("voice"), "voice.wav"), words)
        self.p.data["voice"]["timeline"] = tl
        self.p.set_stage("voice")
        self.p.save()
        self.prog("voice", 1.0, "Khớp xong (" + ("Whisper" if "whisper" in tl["source"] else "khoảng lặng") + ")")
        self.h.event("voice", {})
        return tl

    def recheck(self, tl: dict, said: list[str]) -> None:
        if not (self.cfg["whisper"].get("enabled", True) and self.cfg["whisper"].get("recheck", True)):
            return
        try:
            self.ensure_model("whisper_small", "voice")
        except Exception as e:  # noqa: BLE001
            self.log(f"Bỏ qua bước nghe lại (chưa cài được Whisper: {e})")
            return
        # Whisper chỉ nghe câu mới đọc: câu cũ (cùng tệp giọng) lấy lại kết quả lần trước, nên đổi thứ tự cảnh
        # hay kéo dài khoảng nghỉ không phải nghe lại cả bài.
        cache = self.p.data["voice"].setdefault("heard", {})
        sents_ = self.p.sentences()
        keys = [self.voice_key(x, (sents_[k].get("voice") or sents_[k].get("scene_voice") or "")
                               if k < len(sents_) else "") for k, x in enumerate(said)]
        todo = [k for k in range(len(tl["sentences"])) if k < len(keys) and keys[k] not in cache]
        if todo:
            self.prog("voice", 0.92, f"Whisper nghe lại {len(todo)} câu")
            items = AV.cut_sentences(os.path.join(self.p.sub("voice"), "voice.wav"), tl, self.p.sub("voice", "check"))
            items = [i for i in items if i["id"] in todo]
            try:
                got = run_worker("whisper_worker.py", {"model": M.model_dir("whisper_small"), "lang": "vi",
                                                       "items": [{"id": str(i["id"]), "audio": i["audio"]}
                                                                 for i in items]},
                                 threads=self.threads(), log=self.log, cancelled=self.h.cancelled, pack="whisper")
            except Exception as e:  # noqa: BLE001
                self.log(f"Whisper lỗi, bỏ qua bước nghe lại: {e}")
                return
            for e in got:
                if e.get("type") == "item":
                    cache[keys[int(e["id"])]] = " ".join(w[0] for w in (e.get("words") or []))
        heard = {k: cache[keys[k]] for k in range(min(len(keys), len(tl["sentences"]))) if keys[k] in cache}
        spoken = dict(enumerate(said))
        flags = AV.recheck(tl, heard, spoken)
        self.p.data["voice"]["flags"] = flags
        if flags:
            self.log(f"Whisper thấy {len(flags)} câu nghe khác lời, anh nghe lại trên Timeline.")

    # ------------------------------------------------------------ 4. ảnh minh hoạ
    def images(self, only: Optional[list[str]] = None, force: bool = False) -> dict:
        if self.p.engine == "media":      # Video thuyết minh dùng ảnh, video thật của anh, không vẽ ảnh AI
            self.p.set_stage("images")
            self.p.save()
            return {"made": 0, "needed": 0}
        need = []
        for i, sc in enumerate(self.p.scenes):
            sid = sc.get("id", str(i))
            if only is not None and sid not in only:
                continue
            im = self.p.image_for(sid)
            if im and im.get("path") and os.path.exists(im["path"]) and not force:
                continue
            prompt = (sc.get("image_prompt") or "").strip()
            if prompt:
                need.append((sid, prompt))
        made = 0
        if need and (self.cfg["image"].get("ai_fill", True) or only is not None):
            eng = self.cfg["image"].get("engine") or "sdxl_turbo"
            self.ensure_model(eng, "images")
            idir = self.p.sub("images")
            items = []
            for k, (sid, prompt) in enumerate(need):
                out = os.path.join(idir, f"ai_{sid}_{sha(prompt)}.png")
                items.append({"id": sid, "prompt": prompt + IMG_SAFE, "negative": IMG_NEG,
                              "seed": 1000 + k + (int(time.time()) % 9973 if force else 0),
                              "width": 768, "height": 512, "out": out})
            done = [0]

            def ev(e):
                if e.get("type") == "item":
                    done[0] += 1
                    self.p.set_image(e["id"], e.get("out"), ai=True, credit="Ảnh minh hoạ do AI tạo",
                                     prompt=next((p for s, p in need if s == e["id"]), ""))
                    sc = next((x for x in self.p.scenes if x.get("id") == e["id"]), None)
                    if sc is not None:
                        ensure_photo_slot(sc)
                    self.prog("images", 0.5 + 0.5 * done[0] / len(items), f"Vẽ ảnh {done[0]}/{len(items)}")
                    self.h.event("image", {"scene": e["id"], "path": e.get("out")})
            run_worker("image_worker.py", {"engine": eng, "model": M.model_dir(eng), "steps": 1, "size": [768, 512],
                                           "items": items}, threads=self.threads(), on_event=ev, log=self.log,
                       cancelled=self.h.cancelled, pack="image")
            made = done[0]
        self.p.set_stage("images")
        self.p.save()
        self.prog("images", 1.0, "Xong")
        return {"made": made, "needed": len(need)}

    # ------------------------------------------------------------ 5. bản nháp từng cảnh
    def plan(self, ratio="16x9", fps=None) -> dict:
        tl = self.p.data["voice"].get("timeline")
        if not tl:
            raise RuntimeError("Chưa có giọng đọc.")
        if self.p.engine == "media":
            self.prepare_media()
        pl = self.p.render_plan(self.cfg)
        if fps:
            pl["fps"] = fps
        return pl

    def write_plan(self, pl: dict, name: str) -> str:
        path = os.path.join(self.p.sub("work"), name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(pl, f, ensure_ascii=False)
        return path

    def scene_ranges(self, pl: dict) -> list[tuple[int, int]]:
        from .render.factory import scene_ranges_sec
        fps = pl["fps"]
        times = scene_ranges_sec(pl)
        total = chunk.total_frames(pl)
        starts = [0] + [int(round(t[0] * fps)) for t in times[1:]]
        ends = starts[1:] + [total]
        return list(zip(starts, ends))

    def draft(self, ratio="16x9") -> str:
        """Bản nhẹ 480p, 15 khung/giây, mỗi cảnh một đoạn riêng; cảnh không đổi thì giữ đoạn cũ."""
        pl = self.plan(ratio, fps=15)
        pl["credits_dur"] = 4.0
        plan_path = self.write_plan(pl, f"draft_{ratio}.json")
        cache = self.p.sub("cache", "tex")
        ddir = self.p.sub("draft", ratio)
        prev = self.p.data.setdefault("previews", {}).setdefault(ratio, {})
        ranges = self.scene_ranges(pl)
        global_key = sha(json.dumps([pl["timeline"]["duration"], pl.get("brand"), pl.get("subtitles"),
                                     pl["seed"], pl["tone"], pl.get("engine"), pl.get("theme"),
                                     pl.get("theme_data"), pl.get("engine_version")], ensure_ascii=False,
                                    sort_keys=True))
        jobs, keys = [], []
        for i, (f0, f1) in enumerate(ranges):
            sc = pl["scenes"][i]
            nb = [pl["scenes"][j] for j in (i - 1, i + 1) if 0 <= j < len(pl["scenes"])]
            k = sha(global_key, f0, f1, json.dumps([sc, nb], ensure_ascii=False, sort_keys=True),
                    json.dumps([s for s in pl["timeline"]["sentences"] if s["scene"] == i], ensure_ascii=False),
                    *media_mtimes([sc] + nb))
            out = os.path.join(ddir, f"scene_{i:03d}_{k}.mp4")
            keys.append(out)
            if not os.path.exists(out):
                jobs.append({"plan": plan_path, "ratio": ratio, "scale": 0.25 if ratio == "16x9" else 0.25,
                             "cache": cache, "f0": f0, "f1": f1, "out": out, "crf": 28, "preset": "veryfast",
                             "preview": os.path.join(ddir, "live.jpg"), "scene": i})
        # đoạn cuối (màn hình nguồn) nằm trong cảnh cuối
        if jobs:
            chunk.warm(pl, ratio, cache)
            self.log(f"Dựng bản nháp {len(jobs)}/{len(ranges)} cảnh")

            def on_done(job):
                i = job["scene"]
                thumb = job["out"][:-4] + ".jpg"
                try:
                    mid = (job["f1"] - job["f0"]) / 2 / 15
                    grab_frame(job["out"], mid, thumb)
                except Exception:  # noqa: BLE001
                    thumb = ""
                prev[str(i)] = {"video": job["out"], "thumb": thumb}
                self.h.event("scene_preview", {"scene": i, "thumb": thumb, "video": job["out"], "ratio": ratio})

            chunk.run_jobs(jobs, self.workers(), lambda a, b: self.prog("draft", 0.05 + 0.8 * a / b,
                                                                          f"Dựng cảnh nháp {a}/{b} khung"),
                           self.h.cancelled, on_done)
        for i, out in enumerate(keys):
            prev.setdefault(str(i), {"video": out, "thumb": out[:-4] + ".jpg"})
            prev[str(i)]["video"] = out
        for f in os.listdir(ddir):
            fp = os.path.join(ddir, f)
            if f.startswith("scene_") and fp not in keys and not any(fp == k[:-4] + ".jpg" for k in keys):
                try:
                    os.remove(fp)
                except OSError:
                    pass
        self.prog("draft", 0.88, "Trộn nhạc và giọng")
        audio = self.mix_audio(pl, ratio, os.path.join(self.p.sub("work"), "draft_mix.wav"), lufs=-16)
        out = os.path.join(self.p.sub("draft"), f"draft_{ratio}.mp4")
        concat_and_mux(keys, audio, out, loudnorm=False)
        self.p.data["outputs"]["draft"] = out
        self.p.set_stage("draft")
        self.p.save()
        self.prog("draft", 1.0, "Bản nháp xong")
        self.h.event("draft", {"path": out})
        return out

    def workers(self) -> int:
        return int(self.cfg["video"].get("workers") or 0) or chunk.auto_workers()

    def mix_audio(self, pl: dict, ratio: str, out: str, lufs=None) -> str:
        from .render.factory import make_renderer
        r = make_renderer(pl, ratio, scale=0.25, cache_dir=self.p.sub("cache", "tex"))
        ap = r.audio_plan()
        v = self.cfg["video"]
        music = v.get("music", "builtin")
        mood = self.p.data.get("music_mood") or v.get("music_mood") or default_mood(self.p)
        AM.mix(os.path.join(self.p.sub("voice"), "voice.wav"), ap, out, mood=mood,
               music_volume=float(self.p.data.get("music_volume", v.get("music_volume", 0.5))),
               sfx=bool(v.get("sfx", True)), music_file=music if music not in ("builtin", "none") else None,
               lufs=float(lufs if lufs is not None else v.get("lufs", -14)), with_music=music != "none")
        return out

    # ------------------------------------------------------------ 6. bản đẹp
    def render(self, ratios: Optional[list[str]] = None, shorts: Optional[bool] = None) -> dict:
        v = self.cfg["video"]
        ratios = ratios or self.p.data.get("ratios") or v.get("ratios") or ["16x9"]
        q = self.p.data.get("quality") or v.get("quality", "1080")
        scale = 1.0 if q == "1080" else 2 / 3
        outd = self.out_dir()
        res = {}
        if self.p.engine == "media":
            from .story import narration as N
            bad = N.check_numbers(self.p.scenes, self.p.data.get("sources"))
            if bad:
                lst = "; ".join(f"cảnh {b['scene'] + 1}: {b['value']}" for b in bad[:6])
                raise RuntimeError("Chưa dựng bản đẹp: có số trên màn hình chưa tìm thấy trong câu nguồn (" + lst +
                                   "). Anh sửa ở bước Cảnh và bìa: ghi đúng số trong câu, hoặc ghi câu nguồn.")
        for n, ratio in enumerate(ratios):
            self.stop_check()
            pl = self.plan(ratio)
            plan_path = self.write_plan(pl, f"final_{ratio}.json")
            seg_dir = self.p.sub("work", "seg_" + ratio)
            base, span = n / len(ratios), 1 / len(ratios)
            segs = chunk.render_parallel(
                plan_path, ratio, seg_dir, scale=scale, workers=self.workers(), cache=self.p.sub("cache", "tex"),
                crf=int(v.get("crf", 20)), preview=os.path.join(self.p.sub("work"), "live.jpg"),
                progress=lambda a, b, _b=base, _s=span, _r=ratio: self.prog(
                    "render", _b + _s * 0.9 * a / b, f"Khung {_r.replace('x', ':')}: {a}/{b}"),
                should_stop=self.h.cancelled, log=self.log)
            self.prog("render", base + span * 0.92, "Trộn âm thanh")
            audio = self.mix_audio(pl, ratio, os.path.join(self.p.sub("work"), f"mix_{ratio}.wav"))
            out = os.path.join(outd, f"{self.p.data.get('slug') or slug_of(self.p)}_{ratio}.mp4")
            brand = self.cfg.get("brand") or {}
            intro = brand.get("intro") if brand.get("intro") and os.path.exists(brand["intro"]) else ""
            outro = brand.get("outro") if brand.get("outro") and os.path.exists(brand["outro"]) else ""
            if intro or outro:
                body = os.path.join(self.p.sub("work"), f"body_{ratio}.mp4")
                concat_and_mux(segs, audio, body, loudnorm=False)
                self.prog("render", base + span * 0.96, "Gắn đoạn mở đầu và đoạn kết của kênh")
                W, H = (1920, 1080) if ratio == "16x9" else (1080, 1920)
                W, H = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2
                self.p.data.setdefault("render_info", {})["intro_dur"] = add_bookends(
                    body, intro, outro, out, W, H, int(pl["fps"]), int(v.get("crf", 20)), float(v.get("lufs", -14)))
                os.remove(body)
            else:
                concat_and_mux(segs, audio, out, loudnorm=False)
                self.p.data.setdefault("render_info", {})["intro_dur"] = 0.0
            self.p.data["outputs"]["video_" + ratio] = out
            try:
                self.prog("render", base + span * 0.98, "Chỉnh độ to chuẩn YouTube")
                self.p.data.setdefault("render_info", {})["lufs_" + ratio] = fix_loudness(out, float(v.get("lufs", -14)))
            except Exception as e:  # noqa: BLE001
                self.log(f"Không đo được độ to: {e}")
            res[ratio] = out
            self.log(f"Xong video {ratio.replace('x', ':')}: {out}")
        if shorts if shorts is not None else (self.p.data.get("shorts", v.get("shorts", False))):
            res["shorts"] = self.shorts(scale)
        self.p.set_stage("render")
        self.p.save()
        self.export()
        self.p.set_stage("done")
        self.p.save()
        self.prog("render", 1.0, "Xong")
        return res

    def out_dir(self) -> str:
        root = C.output_root(self.cfg) if hasattr(C, "output_root") else paths.videos_dir()
        d = os.path.join(root, slug_of(self.p))
        os.makedirs(d, exist_ok=True)
        return d

    def shorts_window(self) -> tuple[float, float]:
        """Chọn khoảng 60 giây hay nhất: mở đầu nếu có cảnh kịch tính gần đầu, không thì quanh cảnh kịch tính."""
        tl = self.p.data["voice"]["timeline"]
        sents = tl["sentences"]
        best, best_score = 0.0, -1.0
        hits = {i for i, sc in enumerate(self.p.scenes) if sc.get("hit")}
        starts = sorted({s["start"] for s in sents})
        for a in starts:
            b = a + 60
            inside = [s for s in sents if s["start"] >= a and s["end"] <= b]
            if not inside:
                continue
            score = len(inside) + 6 * len({s["scene"] for s in inside} & hits) + (4 if a < 5 else 0)
            score += 3 * sum(1 for s in inside if any(c.isdigit() for c in s["text"]))
            if score > best_score:
                best, best_score = a, score
        a = max(0.0, best - 0.6)
        inside = [s for s in sents if s["start"] >= best and s["end"] <= best + 60]
        b = (inside[-1]["end"] + 1.2) if inside else a + 60
        return a, min(b, tl["duration"])

    def shorts(self, scale: float) -> str:
        a, b = self.p.data.get("shorts_range") or self.shorts_window()
        pl = self.plan("9x16")
        pl["credits"] = {}
        plan_path = self.write_plan(pl, "shorts.json")
        fps = pl["fps"]
        seg_dir = self.p.sub("work", "seg_shorts")
        segs = chunk.render_parallel(plan_path, "9x16", seg_dir, scale=scale, workers=self.workers(),
                                     cache=self.p.sub("cache", "tex"), frame_range=(int(a * fps), int(b * fps)),
                                     progress=lambda x, y: self.prog("render", 0.95, f"Shorts {x}/{y}"),
                                     should_stop=self.h.cancelled)
        full = self.mix_audio(pl, "9x16", os.path.join(self.p.sub("work"), "mix_shorts_full.wav"))
        cut = os.path.join(self.p.sub("work"), "mix_shorts.wav")
        run([ffmpeg_bin(), "-y", "-loglevel", "error", "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", full, "-af",
             f"afade=t=in:d=0.3,afade=t=out:st={max(0, b - a - 1.2):.2f}:d=1.2", cut])
        out = os.path.join(self.out_dir(), f"{slug_of(self.p)}_shorts.mp4")
        concat_and_mux(segs, cut, out, loudnorm=True, lufs=float(self.cfg["video"].get("lufs", -14)))
        self.p.data["outputs"]["shorts"] = out
        return out

    # ------------------------------------------------------------ 7. xuất file kèm theo
    def export(self) -> dict:
        from . import exports
        return exports.export_all(self.p, self.cfg, self.out_dir(), self.log)

    def capcut(self) -> str:
        from . import exports
        return exports.capcut(self.p, self.cfg, self.out_dir(), self)

    # ------------------------------------------------------------ chạy nối tiếp
    def run_to_draft(self) -> None:
        if self.p.engine == "media":
            if not self.p.scenes:
                if self.p.data.get("narration"):
                    self.set_narration(self.p.data["narration"])
                else:
                    self.write_narration()
            if not self.p.data["voice"].get("timeline"):
                self.voice()
            if not any(sc.get("shots") for sc in self.p.scenes) and (self.p.data.get("media") or {}).get("items"):
                self.match_media()
            self.draft()
            return
        if not self.p.data.get("sources"):
            self.research()
        if not self.p.scenes:
            self.script()
        if not self.p.data["voice"].get("timeline"):
            self.voice()
        self.images()
        self.draft()


def media_mtimes(scenes: list[dict]) -> list:
    """Ngày sửa của mọi ảnh, video dùng trong các cảnh (bàn hồ sơ: một ảnh; thuyết minh: danh sách shots)."""
    out = []
    for sc in scenes:
        paths_ = [sc.get("image")] + [s.get("path") for s in sc.get("shots") or []]
        for b in sc.get("blocks") or []:
            paths_.append(b.get("image"))
        for x in paths_:
            if x and os.path.exists(x):
                out.append(round(os.path.getmtime(x), 2))
    return out


def has_photo_slot(sc: dict) -> bool:
    return sc.get("frame") == "photo" or (sc.get("main") or {}).get("type") in ("polaroid", "photo") or any(
        e.get("type") in ("polaroid", "photo") for e in sc.get("extras") or [])


def ensure_photo_slot(sc: dict) -> None:
    """Cảnh có ảnh mà chưa có chỗ đặt ảnh: thêm một tấm ảnh polaroid làm đạo cụ phụ."""
    if has_photo_slot(sc):
        return
    ex = list(sc.get("extras") or [])
    if len(ex) >= 2:
        ex.pop()
    ex.insert(0, {"type": "polaroid", "art": "silhouette", "caption": ""})
    sc["extras"] = ex


def slug_of(p: Project) -> str:
    from .story.project import slug
    return p.data.get("slug") or slug(p.title, 50)


def default_mood(p: Project) -> str:
    if p.engine == "media":
        from .render.media.themes import get as get_theme
        from .story import kinds as K
        return get_theme(p.data.get("theme") or K.get(p.data.get("kind") or "").get("theme", "do_vang")).get(
            "music") or "trang_trong"
    mode = p.data.get("mode", "case")
    tpl = p.data.get("template", "")
    if mode == "case":
        return "tension"
    if tpl == "history" or tpl == "bio":
        return "sad" if tpl == "bio" else "explore"
    return "news"
