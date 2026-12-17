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
                     "icon": paths.asset_path("icons", "app.png")})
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
        w.close()
        return {"shots": shots, "font": fam}
    step("window", window)

    ok = all(v.get("ok") for v in res.values())
    res["all_ok"] = ok
    with open(os.path.join(out_dir, "selftest.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, ensure_ascii=False)
    return 0 if ok else 1
