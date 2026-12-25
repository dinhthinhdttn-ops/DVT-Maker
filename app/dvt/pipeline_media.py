"""Các bước riêng của Video thuyết minh, gắn vào Steps: lời bình có sẵn, viết lời bình từ ý tưởng, tư liệu,
AI xem và ghép ảnh, nhập giọng kèm srt, chuẩn bị video."""
from __future__ import annotations

import contextlib
import os
import re

from .story import kinds as K
from .story import match as MT
from .story import media_assets as MA
from .story import narration as N


def parse_srt(path: str) -> list[tuple[float, float, str]]:
    txt = open(path, encoding="utf-8-sig", errors="replace").read().replace("\r", "")
    out = []
    for blk in re.split(r"\n\s*\n", txt):
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", blk)
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        a = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        b = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        text = " ".join(ln.strip() for ln in blk[m.end():].strip().split("\n") if ln.strip())
        text = re.sub(r"<[^>]+>", "", text)
        if text:
            out.append((a, b, text))
    return out


def srt_words(cues) -> list[tuple[str, float, float]]:
    """Mỗi dòng phụ đề rải đều thời gian cho từng chữ (để khớp câu theo chữ như Whisper)."""
    words = []
    for a, b, text in cues:
        ws = text.split()
        if not ws:
            continue
        L = [max(1, len(w)) for w in ws]
        tot = sum(L)
        t = a
        for w, n in zip(ws, L):
            d = (b - a) * n / tot
            words.append((w, t, t + d))
            t += d
    return words


class MediaMixin:
    # ------------------------------------------------------------ AI cho việc xem ảnh, ghép ảnh
    @contextlib.contextmanager
    def media_ai(self):
        """Dùng khoá Gemini hay AI Gateway cho việc xem ảnh, ghép ảnh, tìm vùng chữ trên bìa: theo Cài đặt
        (mục AI ghép ảnh). Để 'theo cài đặt chung' thì dùng như mọi việc AI khác."""
        want = (self.cfg.get("media") or {}).get("ai", "")
        g = self.cfg["gemini"]
        cur = g.get("provider") or "gemini"
        if want not in ("gemini", "gateway") or want == cur:
            yield
            return
        old_gem, old_cfg = self._gem, self.cfg
        self.cfg = dict(old_cfg, gemini=dict(g, provider=want))     # bản sao: không đụng cài đặt chung
        self._gem = None
        try:
            yield
        finally:
            self.cfg, self._gem = old_cfg, old_gem

    # ------------------------------------------------------------ lời bình
    def kind(self) -> dict:
        return K.get(self.p.data.get("kind") or "tong_ket")

    def set_narration(self, text: str, use_ai: bool = True) -> dict:
        """Lời bình có sẵn: tách phần, câu bằng quy tắc; AI (nếu có) chỉ gợi ý chia cảnh và khối số liệu."""
        doc = N.parse(text)
        if not any(p["paras"] for p in doc["parts"]):
            raise RuntimeError("Chưa có lời bình. Anh dán lời bình hoặc mở tệp Word.")
        kind = self.kind()
        scenes, title = N.build_scenes(doc, kind, bool(self.p.data.get("read_headings", True)))
        how = "quy tắc"
        if use_ai:
            try:
                from .render.media import blocks as B
                from .render.media.layouts import ORDER
                self.prog("script", 0.3, "AI gợi ý chia cảnh (chỉ số thứ tự câu)")
                blocks = [b for b in B.available() if b in set(kind.get("blocks") or []) | {"so_lieu", "danh_sach", "bang"}]
                ans = self.gem().generate(self.model("fast"), [{"text": N.ai_prompt(scenes, kind, ORDER, blocks)}],
                                          schema=N.AI_SCHEMA, temperature=0.3, max_tokens=16384)
                got = N.apply_ai(scenes, ans or {}, ORDER, blocks)
                if got:
                    scenes, how = got, "AI gợi ý"
                else:
                    self.log("AI chia cảnh chưa đúng (thiếu, thừa hoặc đổi chữ), dùng cách chia bằng quy tắc")
            except Exception as e:  # noqa: BLE001
                self.log(f"Không dùng được AI để chia cảnh ({str(e)[:160]}), chia bằng quy tắc")
        old = {sc.get("id"): sc for sc in self.p.scenes}
        for sc in scenes:                 # giữ ảnh và bìa đã chọn nếu cảnh còn y nguyên câu
            o = old.get(sc.get("id"))
            if o and [s["display"] for s in o.get("say") or []] == [s["display"] for s in sc.get("say") or []]:
                for k in ("shots", "cover", "alts", "layout", "blocks", "title", "caption", "side"):
                    if k in o and (k != "cover" or sc.get("layout") in ("bia", "ket")):
                        sc[k] = o[k]
        self.p.snapshot()
        self.p.data["script"] = {"title": title or self.p.title, "scenes": scenes, "how": how}
        self.p.data["narration"] = text
        if title and self.p.title in ("", "Video mới"):
            self.p.data["title"] = title[:90]
        self.p.set_stage("script")
        self.p.save()
        self.prog("script", 1.0, f"Chia {len(scenes)} cảnh ({how})")
        self.h.event("script", {})
        return self.p.data["script"]

    def write_narration(self) -> str:
        """Cách B: từ ý tưởng và nguồn, AI viết lời bình theo quy tắc của loại nội dung, rồi đi tiếp như lời có sẵn."""
        kind = self.kind()
        d = self.p.data
        srcs = [s for s in d.get("sources") or [] if s.get("used", True)]
        facts = "\n".join(f"[{s.get('id')}] {s.get('title', '')}: {(s.get('text') or '')[:1800]}" for s in srcs[:8])
        minutes = float(d.get("minutes", 3))
        prompt = (f"Viết lời bình cho một video loại '{kind['label']}' dài khoảng {minutes:g} phút "
                  f"(khoảng {int(minutes * 150)} chữ), tiếng Việt, câu ngắn rõ ràng để đọc thành tiếng.\n"
                  f"Chủ đề: {d.get('topic') or d.get('title')}\n"
                  f"Cấu trúc gợi ý: {', '.join(kind.get('parts') or [])}. Mỗi phần mở bằng một dòng tiêu đề "
                  f"viết hoa dạng 'PHẦN I. TÊN PHẦN'. Dòng đầu tiên là tên video viết hoa.\n"
                  f"Quy tắc: {kind.get('rules', '')} Mọi con số phải lấy từ nguồn dưới đây; không có nguồn thì không "
                  f"nêu số. Không bịa tên người, không bịa trích dẫn.\n\nNGUỒN:\n{facts or '(chưa có nguồn)'}\n\n"
                  "Chỉ trả về lời bình, không thêm giải thích.")
        self.prog("script", 0.2, "AI viết lời bình")
        g = self.gem()
        g.on_text = self._live_writing("script")
        try:
            text = g.generate(self.model("write"), [{"text": prompt}], temperature=0.6, max_tokens=8192)
        finally:
            g.on_text = None
        text = str(text or "").strip()
        if not text:
            raise RuntimeError("AI chưa viết được lời bình.")
        self.set_narration(text, use_ai=True)
        for sc in self.p.scenes:
            for s in sc.get("say") or []:
                s["locked"] = False
        self.p.save()
        return text

    # ------------------------------------------------------------ tư liệu
    def add_media(self, paths_: list[str]) -> dict:
        r = MA.add(self.p, paths_, lambda f, t: self.prog("images", f * 0.95, t), self.h.cancelled)
        self.log(f"Thêm {r['added']} tư liệu" + (f", bỏ {r['skipped']} đã có" if r["skipped"] else "")
                 + (f", {r['dups']} ảnh trùng" if r["dups"] else ""))
        self.prog("images", 1.0, "Xong")
        self.h.event("media", {})
        return r

    def describe_media(self) -> int:
        items = MA.usable(self.p)
        with self.media_ai():
            gem, model = self.gem(), self.model("fast")
        n = MT.describe(gem, model, items, lambda f, t: self.prog("images", f, t),
                        self.h.cancelled)
        self.p.save()
        self.log(f"AI đã xem {n} tư liệu")
        self.h.event("media", {})
        return n

    def match_media(self, use_ai: bool = True) -> dict:
        items = MA.usable(self.p)
        if not items:
            raise RuntimeError("Chưa có tư liệu. Anh thêm ảnh, video ở bước này trước.")
        ai = None
        if use_ai:
            try:
                if any(not it.get("desc") for it in items) and self.p.data.get("media", {}).get("ai_ok"):
                    self.describe_media()
                self.prog("images", 0.6, "AI ghép tư liệu với câu")
                with self.media_ai():
                    gem, model = self.gem(), self.model("fast")
                ai = MT.ai_match(gem, model, self.p.scenes, items)
            except Exception as e:  # noqa: BLE001
                self.log(f"Không dùng được AI để ghép ({str(e)[:160]}), ghép theo tên thư mục và thứ tự")
                ai = None
        self.p.snapshot()
        st = MT.assign(self.p.scenes, items, ai, bool(self.p.data.get("allow_reuse")))
        self.p.data.setdefault("media", {})["matched"] = "ai" if ai else "rule"
        self.p.set_stage("images")
        self.p.save()
        self.log(f"Ghép {st['shots']} tư liệu cho {st['scenes']} cảnh"
                 + (f", {st['flagged']} chỗ chưa chắc anh xem lại" if st["flagged"] else "")
                 + (f", loại {st['conflicts']} ảnh có chữ trái lời đọc" if st["conflicts"] else ""))
        self.prog("images", 1.0, "Xong")
        self.h.event("media", {})
        return st

    def prepare_media(self) -> None:
        from .story.media_plan import prepare_proxies
        tl = self.p.data["voice"].get("timeline")
        if tl:
            dur = {str(s.get("id")): (s["start"], s["end"]) for s in tl["sentences"]}
            for sc in self.p.scenes:
                MT.spread_shots(sc, dur)
        n = prepare_proxies(self.p, 25, 1600, None, self.h.cancelled)
        if n:
            self.log(f"Chuẩn bị {n} đoạn video")

    # ------------------------------------------------------------ giọng có sẵn kèm srt
    def import_srt(self, audio: str, srt: str) -> dict:
        from .audio import voice as AV
        cues = parse_srt(srt)
        if not cues:
            raise RuntimeError("Tệp srt không có dòng phụ đề nào.")
        sents = [{"scene": s["scene"], "text": s["display"], "keywords": s["keywords"], "id": s["id"]}
                 for s in self.p.sentences()]
        tl = AV.import_voice(audio, sents, os.path.join(self.p.sub("voice"), "voice.wav"), srt_words(cues))
        tl["source"] = tl["source"].replace("whisper", "srt")
        v = self.p.data["voice"]
        v.update({"timeline": tl, "mode": "import", "file": audio, "srt": srt})
        self.p.set_stage("voice")
        self.p.save()
        self.log(f"Khớp {len(sents)} câu theo phụ đề ({tl['source']})")
        self.h.event("voice", {})
        return tl
