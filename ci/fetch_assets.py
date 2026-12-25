"""Fetch what the Windows build bundles but the repo does not keep (run on the CI runner).

python ci/fetch_assets.py
  assets/fonts/   Inter (UI), Playwrite VN and Patrick Hand (hand-written text), Montserrat and Lora
                  (Video thuyết minh) + their licences
  ffmpeg/         ffmpeg.exe, ffprobe.exe (BtbN static GPL build, newest stable branch) + licence
  python/         a standalone CPython 3.11 the app uses to create the engine venvs
"""
import io
import json
import os
import sys
import re
import shutil
import tarfile
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKEN = os.environ.get("GH_TOKEN", "")
FONTS = os.path.join(ROOT, "assets", "fonts")


def get(url: str, api: bool = False) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "dvt-build"})
    if TOKEN and "api.github.com" in url:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            print("retry", url, e)
            if i == 3:
                raise
    raise RuntimeError(url)


def release_assets(repo: str, tag: str = "latest") -> list[dict]:
    path = "latest" if tag == "latest" else f"tags/{tag}"
    return json.loads(get(f"https://api.github.com/repos/{repo}/releases/{path}"))["assets"]


def fonts():
    os.makedirs(FONTS, exist_ok=True)
    a = [x for x in release_assets("rsms/inter") if re.match(r"Inter-[\d.]+\.zip$", x["name"])][0]
    print("Inter:", a["name"])
    z = zipfile.ZipFile(io.BytesIO(get(a["browser_download_url"])))
    for n in z.namelist():
        base = os.path.basename(n)
        if base in ("Inter-Regular.ttf", "Inter-Bold.ttf", "Inter-SemiBold.ttf") and "extras/ttf" in n:
            open(os.path.join(FONTS, base), "wb").write(z.read(n))
        if base == "LICENSE.txt":
            open(os.path.join(FONTS, "Inter-LICENSE.txt"), "wb").write(z.read(n))
    gf = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
    var = get(gf + "playwritevn/PlaywriteVN%5Bwght%5D.ttf")
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer
    f = TTFont(io.BytesIO(var))
    inst = instancer.instantiateVariableFont(f, {"wght": 400})
    inst.save(os.path.join(FONTS, "PlaywriteVN-Regular.ttf"))
    open(os.path.join(FONTS, "PlaywriteVN-OFL.txt"), "wb").write(get(gf + "playwritevn/OFL.txt"))
    open(os.path.join(FONTS, "PatrickHand-Regular.ttf"), "wb").write(get(gf + "patrickhand/PatrickHand-Regular.ttf"))
    open(os.path.join(FONTS, "PatrickHand-OFL.txt"), "wb").write(get(gf + "patrickhand/OFL.txt"))
    # Video thuyết minh: Montserrat (headings, numbers) and Lora (serif) at fixed weights, with full Vietnamese
    for folder, fname, fam, weights in (
            ("montserrat", "Montserrat%5Bwght%5D.ttf", "Montserrat",
             (("Regular", 400), ("SemiBold", 600), ("Bold", 700), ("ExtraBold", 800))),
            ("lora", "Lora%5Bwght%5D.ttf", "Lora", (("Regular", 400), ("SemiBold", 600), ("Bold", 700)))):
        data = get(gf + folder + "/" + fname)
        for wname, wv in weights:
            inst = instancer.instantiateVariableFont(TTFont(io.BytesIO(data)), {"wght": wv})
            inst.save(os.path.join(FONTS, f"{fam}-{wname}.ttf"))
        open(os.path.join(FONTS, fam + "-OFL.txt"), "wb").write(get(gf + folder + "/OFL.txt"))
    for n in ("Montserrat-ExtraBold.ttf", "Lora-Bold.ttf"):
        cm = TTFont(os.path.join(FONTS, n)).getBestCmap()
        assert all(ord(c) in cm for c in "ỮẶỸữặỹĐđ"), n
    # symbols and line-style emoji for the button icons, so they never depend on the PC's own fonts
    for folder, fname, out in (("notoemoji", "NotoEmoji%5Bwght%5D.ttf", "NotoEmoji-Regular.ttf"),
                               ("notosanssymbols", "NotoSansSymbols%5Bwght%5D.ttf", "NotoSansSymbols-Regular.ttf"),
                               ("notosanssymbols2", "NotoSansSymbols2-Regular.ttf", "NotoSansSymbols2-Regular.ttf")):
        data = get(gf + folder + "/" + fname)
        f = TTFont(io.BytesIO(data))
        if "fvar" in f:
            f = instancer.instantiateVariableFont(f, {"wght": 400})
        f.save(os.path.join(FONTS, out))
        open(os.path.join(FONTS, out.split("-")[0] + "-OFL.txt"), "wb").write(get(gf + folder + "/OFL.txt"))
    sys.path.insert(0, os.path.join(ROOT, "app"))
    from dvt.ui.fonts import SYMBOLS
    have = set()
    for n in os.listdir(FONTS):
        if n.endswith(".ttf") and not n.startswith(("Playwrite", "PatrickHand")):
            have |= set(TTFont(os.path.join(FONTS, n)).getBestCmap())
    missing = [c for c in SYMBOLS if ord(c) not in have]
    print("symbols covered:", len(SYMBOLS) - len(missing), "/", len(SYMBOLS), "missing:", [hex(ord(c)) for c in missing])
    assert not missing, [hex(ord(c)) for c in missing]
    for n in ("Inter-Regular.ttf", "Inter-Bold.ttf", "PlaywriteVN-Regular.ttf", "PatrickHand-Regular.ttf"):
        assert os.path.getsize(os.path.join(FONTS, n)) > 20000, n


def ffmpeg():
    pat = re.compile(r"ffmpeg-n([\d.]+)-latest-win64-gpl(?:-[\d.]+)?\.zip$")
    master = re.compile(r"ffmpeg-(?:master-latest|N-\d+-g[0-9a-f]+)-win64-gpl\.zip$")
    latest = release_assets("BtbN/FFmpeg-Builds")
    pool = list(latest)
    try:   # bản ổn định (n7.x, n8.x) có thể nằm ở các bản phát hành trước
        for rel in json.loads(get("https://api.github.com/repos/BtbN/FFmpeg-Builds/releases?per_page=15")):
            pool += rel.get("assets", [])
    except Exception as e:  # noqa: BLE001
        print("ffmpeg: release list failed:", e)
    names = [x for x in pool if pat.match(x["name"])]
    if names:
        a = max(names, key=lambda x: tuple(int(v) for v in pat.match(x["name"]).group(1).split(".") if v))
    else:
        alt = [x for x in latest if master.match(x["name"])] or [x for x in pool if master.match(x["name"])]
        if not alt:
            raise SystemExit("ffmpeg: no win64 gpl zip in BtbN latest: " + ", ".join(x["name"] for x in latest))
        a = alt[0]
    print("ffmpeg:", a["name"])
    z = zipfile.ZipFile(io.BytesIO(get(a["browser_download_url"])))
    dst = os.path.join(ROOT, "ffmpeg")
    os.makedirs(dst, exist_ok=True)
    for n in z.namelist():
        base = os.path.basename(n)
        if base in ("ffmpeg.exe", "ffprobe.exe", "LICENSE.txt"):
            open(os.path.join(dst, base), "wb").write(z.read(n))
    assert os.path.exists(os.path.join(dst, "ffmpeg.exe"))


def python():
    a = [x for x in release_assets("astral-sh/python-build-standalone")
         if re.match(r"cpython-3\.11\.\d+\+\d+-x86_64-pc-windows-msvc-install_only\.tar\.gz$", x["name"])][0]
    print("python:", a["name"])
    t = tarfile.open(fileobj=io.BytesIO(get(a["browser_download_url"])), mode="r:gz")
    shutil.rmtree(os.path.join(ROOT, "python"), ignore_errors=True)
    t.extractall(ROOT, filter="data")   # the archive's top folder is python/
    assert os.path.exists(os.path.join(ROOT, "python", "python.exe"))


if __name__ == "__main__":
    fonts()
    ffmpeg()
    python()
    print("assets ok")
