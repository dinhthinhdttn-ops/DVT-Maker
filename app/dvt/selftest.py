"""`DVT Maker.exe --selftest <thư mục>`: kiểm một bản đã đóng gói mà không cần mô hình AI hay mạng.

Kiểm tệp đi kèm (font, ffmpeg, từ điển, worker), bộ đọc số và đơn vị, dựng thử một video 2 cảnh từ đầu tới cuối
(giọng giả, bản nháp chạy song song nhiều tiến trình, bản đẹp 720p, phụ đề, ảnh bìa, gói CapCut), tạo venv bằng
Python đi kèm, rồi mở cửa sổ ẩn ở 3 cỡ màn hình và chụp mọi trang. Ghi selftest.json; mã thoát 0 = đạt."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import traceback

SCENES = [
    {"id": "mo-dau", "title": "Mở hồ sơ", "style": "desk", "camera": "push", "transition": "fly", "hit": True,
     "say": ["Ngày 12/3/2024, 3 bị can bị truy tố vì chiếm đoạt 1,5 tỷ đồng.",
             "Đường dây dùng 120 tài khoản Facebook."],
     "main": {"type": "folder", "label": "HỒ SƠ VỤ ÁN", "lines": ["Vụ lừa đảo qua mạng", "Năm 2024"], "stamp": "MẬT"},
     "extras": [{"type": "polaroid", "art": "silhouette", "caption": "Không công bố ảnh"}]},
    {"id": "ban-do", "title": "Dòng tiền", "style": "map", "camera": "pan", "transition": "flip",
     "say": ["Tiền đi qua 35 tài khoản trung gian trong 48 giờ.", "Cơ quan điều tra đã phong toả phần lớn số tiền."],
     "main": {"type": "typewriter", "text": "35 tài khoản.\n48 giờ.\n1,5 tỷ đồng."}},
]

READS = {  # câu viết -> chữ phải có trong lời đọc
    "Quãng đường 35km.": "ba mươi lăm ki lô mét",
    "Ngày 12/3/2024": "ngày mười hai tháng ba năm hai nghìn không trăm hai mươi tư",
    "chiếm đoạt 1,5 tỷ đồng": "một phẩy năm tỷ đồng",
}


MEDIA_TEXT = """TỔNG KẾT NĂM 2026
PHẦN I. KẾT QUẢ NỔI BẬT
Năm 2026, xã vận động được 129.100.000 đồng cho Quỹ Vì người nghèo. Từ nguồn quỹ, xã trao 50 xe đạp và 101 suất quà.
Các việc chính gồm: tuyên truyền, vận động Nhân dân; chăm lo an sinh xã hội; xây dựng nông thôn mới.
PHẦN II. PHƯƠNG HƯỚNG
Năm tới, xã tiếp tục phát huy sức mạnh đoàn kết, chăm lo đời sống Nhân dân.
Xin trân trọng cảm ơn!"""


def run(out_dir: str) -> int:
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    root = os.path.join(tempfile.gettempdir(), "dvt_maker_selftest_root")
    import shutil
    shutil.rmtree(root, ignore_errors=True)
    os.environ["DVT_ROOT"] = root
    res: dict = {}

    def step(name, fn):
        t = time.time()
        try:
            res[name] = {"ok": True, **(fn() or {})}
        except Exception as e:  # noqa: BLE001
            res[name] = {"ok": False, "err": repr(e), "tb": traceback.format_exc()[-2500:]}
        res[name]["sec"] = round(time.time() - t, 1)
        print(name, "OK" if res[name]["ok"] else "LỖI " + res[name]["err"], flush=True)

    from . import paths

    def files():
        from .engines.runner import workers_dir
        from .render.video import ffmpeg_bin
        from .text import lexicon as L
        need = {w: os.path.join(workers_dir(), w + ".py") for w in
                ("image_worker", "tts_worker", "whisper_worker", "download_worker", "common")}
        need.update({"font_inter": paths.asset_path("fonts", "Inter-Regular.ttf"),
                     "font_inter_bold": paths.asset_path("fonts", "Inter-Bold.ttf"),
                     "font_hand": paths.asset_path("fonts", "PatrickHand-Regular.ttf"),
                     "font_montserrat": paths.asset_path("fonts", "Montserrat-ExtraBold.ttf"),
                     "font_lora": paths.asset_path("fonts", "Lora-Bold.ttf"),
                     "icon": paths.asset_path("icons", "app.png")})
        from .story import styles as S_
        need.update({f"preview_{k}": paths.asset_path("previews", f"{k}.mp4") for k in S_.MIX_ORDER
                     if not S_.MIXES[k].get("custom")})
        miss = [k for k, p in need.items() if not os.path.exists(p)]
        if miss:
            raise FileNotFoundError(", ".join(miss))
        n = L.count()
        if n < 1500:
            raise RuntimeError(f"từ điển chỉ có {n} mục")
        r = subprocess.run([ffmpeg_bin(), "-version"], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("ffmpeg không chạy")
        return {"ffmpeg": ffmpeg_bin(), "app_dir": paths.app_dir(), "data_root": paths.data_root(), "lexicon": n}
    step("files", files)

    def reading():
        from .text import normalize
        nz = normalize.Normalizer({}, "nghìn")
        bad = {}
        for src, want in READS.items():
            got = nz.spoken(src).lower().replace("-", " ")
            if want not in got:
                bad[src] = got
        if bad:
            raise RuntimeError(json.dumps(bad, ensure_ascii=False))
        return {"cases": len(READS)}
    step("reading", reading)

    state = {}

    def video():
        import numpy as np
        import soundfile as sf
        from . import config as C
        from . import qa
        from .pipeline import Hooks, Steps
        from .render.video import probe_duration
        from .story.project import Project, new_sentence
        from .text import normalize
        p = Project.create("Tự kiểm tra", "case")
        scenes = []
        for sc in SCENES:
            sc = json.loads(json.dumps(sc))
            sc["say"] = [new_sentence(x, x, ["S1"]) for x in sc["say"]]
            scenes.append(sc)
        p.data["script"] = {"title": p.title, "hook": "", "warning": "Vụ việc đang được điều tra.", "scenes": scenes}
        p.data["sources"] = [{"id": "S1", "kind": "link", "url": "https://example.com/bai-bao", "title": "Bài mẫu",
                              "outlet": "Báo mẫu", "used": True}]
        p.save()
        cfg = C.load()
        cfg["whisper"]["enabled"] = False
        cfg["image"]["ai_fill"] = False
        cfg["video"]["quality"] = "720"
        cfg["video"]["workers"] = 2
        logs = []
        st = Steps(p, cfg, Hooks(log=logs.append))
        nz = normalize.Normalizer({}, "nghìn")
        rng = np.random.default_rng(1)
        for x in p.sentences():      # giọng giả: tiếng ồn có hình bao, dài theo số chữ
            sp = nz.spoken(x["spoken"])
            n = int(len(sp.split()) / 2.8 * 48000)
            sig = rng.normal(0, 0.08, n) * np.sin(np.linspace(0, np.pi * len(sp.split()), n)) ** 2
            sf.write(os.path.join(p.sub("voice"), st.voice_key(sp) + ".wav"), sig.astype(np.float32), 48000)
        t = time.time()
        tl = st.voice()
        st.images()
        draft = st.draft("16x9")
        t_draft = time.time() - t
        t = time.time()
        r = st.render(["16x9"], shorts=False)
        t_render = time.time() - t
        cap = st.capcut()
        outs = p.data["outputs"]
        need = ["draft", "video_16x9", "srt", "thumb", "youtube", "sources"]
        miss = [k for k in need if not outs.get(k) or not os.path.exists(outs[k])]
        if miss:
            raise RuntimeError("thiếu " + ", ".join(miss))
        d = probe_duration(r["16x9"])
        plan = json.load(open(os.path.join(p.sub("work"), "final_16x9.json"), encoding="utf-8"))
        from .render.chunk import total_frames
        want = total_frames(plan) / plan["fps"]
        if abs(d - want) > 1.0 or d < tl["duration"]:
            raise RuntimeError(f"video dài {d:.1f} giây, cần {want:.1f} giây (giọng {tl['duration']:.1f} giây)")
        for k in ("video_16x9", "thumb", "srt"):
            shutil.copy(outs[k], os.path.join(out_dir, os.path.basename(outs[k])))
        state["project"] = p.folder
        return {"voice_sec": round(tl["duration"], 1), "video_sec": round(d, 1), "draft_sec": round(t_draft, 1),
                "render_sec": round(t_render, 1), "capcut": os.path.isdir(cap) if cap else False,
                "qa": qa.summary(qa.check(p, cfg)), "draft": os.path.basename(draft)}
    step("video", video)

    def media():
        """Video thuyết minh: lời bình có sẵn, ảnh và video mẫu, bìa bóc lớp, dựng nháp và bản đẹp 720p."""
        import numpy as np
        import soundfile as sf
        from PIL import Image, ImageDraw, ImageFont
        from . import config as C
        from . import sample_media as SM
        from .pipeline import Hooks, Steps
        from .render.media import draw as D
        from .render.video import ffmpeg_bin, probe_duration
        from .story import cover_split as CS
        from .story.project import Project
        from .text import normalize
        p = Project.create("Tự kiểm tra thuyết minh", "media", engine="media")
        p.data.update({"kind": "tong_ket", "theme": "do_vang", "read_headings": True})
        cfg = C.load()
        cfg["whisper"]["enabled"] = False
        cfg["video"]["quality"] = "720"
        cfg["video"]["workers"] = 2
        logs = []
        st = Steps(p, cfg, Hooks(log=logs.append))
        st.set_narration(MEDIA_TEXT, use_ai=False)
        d = os.path.join(p.folder, "tu_lieu")
        SM.make_set(d, 6, 1, ffmpeg_bin())
        st.add_media([d])
        st.match_media(use_ai=False)
        # bìa mở đầu: bìa hoàn chỉnh vẽ sẵn, tool bóc lớp
        W, H = 1280, 720
        im = Image.new("RGB", (W, H), (150, 20, 26))
        dr = ImageDraw.Draw(im)
        dr.text((W // 2, 330), "TỔNG KẾT NĂM 2026", font=ImageFont.truetype(D.font_path("montserrat", "ExtraBold"), 70),
                fill=(255, 214, 90), anchor="mm")
        dr.text((W // 2, 420), "Ủy ban xã Đức Lương", font=ImageFont.truetype(D.font_path("montserrat", "Bold"), 38),
                fill=(255, 214, 90), anchor="mm")
        cov = os.path.join(p.folder, "bia_goc.png")
        im.save(cov)
        res = CS.split(cov, CS.find_text_regions(CS.load(cov)), os.path.join(p.folder, "covers", "boc"))
        if not res["ok"]:
            raise RuntimeError("bóc lớp bìa chưa đạt: " + json.dumps(res["check"], ensure_ascii=False))
        p.scenes[0]["cover"] = res
        p.save()
        nz = normalize.Normalizer({}, "nghìn")
        rng = np.random.default_rng(2)
        for x in p.sentences():
            sp = nz.spoken(x["spoken"])
            n = int(len(sp.split()) / 2.8 * 48000)
            sig = rng.normal(0, 0.08, n) * np.sin(np.linspace(0, np.pi * len(sp.split()), n)) ** 2
            sf.write(os.path.join(p.sub("voice"), st.voice_key(sp) + ".wav"), sig.astype(np.float32), 48000)
        tl = st.voice()
        t = time.time()
        draft = st.draft("16x9")
        t_draft = time.time() - t
        t = time.time()
        r = st.render(["16x9"], shorts=False)
        t_render = time.time() - t
        dur = probe_duration(r["16x9"])
        if dur < tl["duration"] - 0.5:
            raise RuntimeError(f"video dài {dur:.1f} giây, giọng {tl['duration']:.1f} giây")
        out = os.path.join(out_dir, "thuyet_minh_16x9.mp4")
        shutil.copy(r["16x9"], out)
        state["media_project"] = p.folder
        return {"scenes": len(p.scenes), "voice_sec": round(tl["duration"], 1), "video_sec": round(dur, 1),
                "draft_sec": round(t_draft, 1), "render_sec": round(t_render, 1), "draft": os.path.basename(draft),
                "cover_psnr": res["check"]["psnr"],
                "shots": sum(len(sc.get("shots") or []) for sc in p.scenes)}
    step("media", media)

    def venv():
        from .engines.runtime import bundled_python
        py = bundled_python()
        d = os.path.join(tempfile.gettempdir(), "dvt_maker_selftest_venv")
        r = subprocess.run([py, "-m", "venv", "--clear", d], capture_output=True, text=True, timeout=300)
        if r.returncode != 0:
            raise RuntimeError(r.stderr[-800:])
        vp = os.path.join(d, "Scripts", "python.exe") if os.name == "nt" else os.path.join(d, "bin", "python")
        v = subprocess.run([vp, "-c", "import sys, ssl, sqlite3; print(sys.version)"], capture_output=True, text=True)
        if v.returncode != 0:
            raise RuntimeError(v.stderr[-800:])
        return {"python": py, "version": v.stdout.strip()}
    step("venv", venv)

    def window():
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication(sys.argv)
        from .ui import fonts
        fam = fonts.apply(app)
        if not fam.lower().startswith("inter"):
            raise RuntimeError(f"không nạp được font Inter đi kèm (đang dùng {fam})")
        from .story.project import Project
        from .ui.main_window import STEPS, TOOLS, MainWindow
        w = MainWindow(app)
        w.show()
        if state.get("project"):
            w.state.open(Project.open(state["project"]))
        names = [s[0] for s in STEPS] + [t[0] for t in TOOLS]
        shots = 0
        for (W, H) in ((1366, 768), (1920, 1080), (1100, 700)):
            w.resize(W, H)
            for n in names:
                w.goto(n, {})
                end = time.time() + 0.15
                while time.time() < end:
                    app.processEvents()
                    time.sleep(0.01)
                w.grab().save(os.path.join(out_dir, f"ui_{W}x{H}_{n}.png"))
                shots += 1
        if state.get("media_project"):           # các trang của Video thuyết minh
            w.state.open(Project.open(state["media_project"]))
            from .ui.main_window import STEPS_MEDIA
            w.resize(1060, 680)
            for n in [s[0] for s in STEPS_MEDIA]:
                w.goto(n, {})
                end = time.time() + 0.2
                while time.time() < end:
                    app.processEvents()
                    time.sleep(0.01)
                w.grab().save(os.path.join(out_dir, f"ui_thuyet_minh_{n}.png"))
                shots += 1
        w.close()
        return {"shots": shots, "font": fam}
    step("window", window)

    ok = all(v.get("ok") for v in res.values())
    res["all_ok"] = ok
    with open(os.path.join(out_dir, "selftest.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, ensure_ascii=False)
    return 0 if ok else 1


def run_packs(out_dir: str) -> int:
    """`DVT Maker.exe --selftest-packs <thư mục>`: bấm Tải về cả 3 mô hình cùng lúc như trong Cài đặt, trên thư mục
    dữ liệu thật (không đặt DVT_ROOT), rồi đọc thử một câu bằng VieNeu và cho Whisper nghe lại.
    Mô hình ảnh (3,5 GB) chỉ cài gói và kiểm import, không tải. Ghi packs.json; mã thoát 0 = đạt."""
    import threading
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    from . import paths
    from .engines import models as M
    from .engines import runtime as RT
    from .engines.runner import run_worker
    res: dict = {"data_root": paths.data_root(), "before": {}}
    for v in ("image", "voice"):
        d = os.path.join(paths.runtime_dir(), v)
        res["before"][v] = "không có" if not os.path.exists(d) else ("tốt" if RT.venv_healthy(d) else "hỏng")
    logs: dict = {}

    def download(key: str):          # giống ModelRow.download trong Cài đặt
        m = M.BY_KEY[key]
        pack = RT.PACK_OF_KIND[m.kind]
        t = time.time()
        lg = logs.setdefault(key, [])
        try:
            RT.ensure([pack], progress=lambda lbl, f: lg.append(f"{f:.2f} {lbl}"), log=lg.append)
            if key != "sdxl_turbo":
                run_worker("download_worker.py", {"sources": [list(s) for s in m.sources()],
                                                  "dest": None if m.cache else M.model_dir(key)}, pack=pack)
                M.mark_installed(key)
            res[key] = {"ok": True}
        except Exception as e:  # noqa: BLE001
            res[key] = {"ok": False, "err": repr(e)[-1500:], "tb": traceback.format_exc()[-2000:]}
        res[key]["sec"] = round(time.time() - t, 1)
        res[key]["log_tail"] = lg[-12:]
        print(key, "OK" if res[key]["ok"] else "LỖI " + res[key]["err"], flush=True)

    ts = [threading.Thread(target=download, args=(k,)) for k in ("sdxl_turbo", "vieneu_turbo", "whisper_small")]
    for t in ts:
        t.start()
    for t in ts:
        t.join()

    def check(name, fn):
        t = time.time()
        try:
            res[name] = {"ok": True, **(fn() or {})}
        except Exception as e:  # noqa: BLE001
            res[name] = {"ok": False, "err": repr(e)[-1500:], "tb": traceback.format_exc()[-2000:]}
        res[name]["sec"] = round(time.time() - t, 1)
        print(name, "OK" if res[name]["ok"] else "LỖI " + res[name]["err"], flush=True)

    def healthy():
        bad = [v for v in ("image", "voice") if not RT.venv_healthy(os.path.join(paths.runtime_dir(), v))]
        if bad:
            raise RuntimeError("pip vẫn hỏng trong: " + ", ".join(bad))
        r = subprocess.run([RT.venv_python("image"), "-c", "import openvino, diffusers, optimum.intel, torch"],
                           capture_output=True, text=True, **_nowin())
        if r.returncode != 0:
            raise RuntimeError(r.stderr[-800:])
        return {"ready": {p: RT.pack_ready(p) for p in ("image", "tts", "whisper")}}
    check("venvs", healthy)

    wav = os.path.join(out_dir, "thu_giong.wav")
    said = "Cơ quan điều tra đã khởi tố vụ án."

    def speak():
        got = run_worker("tts_worker.py", {"precision": "fp32", "items": [{"id": "0", "text": said, "out": wav}]},
                         pack="tts")
        if not got or not os.path.exists(wav):
            raise RuntimeError("VieNeu không tạo được tệp giọng")
        return {"dur": got[0].get("dur")}
    check("vieneu", speak)

    def listen():
        from .render.video import ffmpeg_bin
        w16 = os.path.join(out_dir, "thu_giong16.wav")
        subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", wav, "-ac", "1", "-ar", "16000", w16],
                       check=True, **_nowin())
        got = run_worker("whisper_worker.py", {"model": M.model_dir("whisper_small"), "lang": "vi",
                                               "items": [{"id": "0", "audio": w16}]}, pack="whisper")
        heard = " ".join(w[0] for w in (got[0].get("words") or [])) if got else ""
        if "điều tra" not in heard.lower():
            raise RuntimeError(f"Whisper nghe được: {heard!r}")
        return {"heard": heard}
    check("whisper", listen)

    ok = all(v.get("ok") for k, v in res.items() if isinstance(v, dict) and "ok" in v)
    res["all_ok"] = ok
    with open(os.path.join(out_dir, "packs.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, ensure_ascii=False)
    return 0 if ok else 1


def _nowin() -> dict:
    from .render.video import popen_kwargs
    return popen_kwargs()
