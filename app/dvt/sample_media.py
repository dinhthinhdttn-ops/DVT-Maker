"""Bộ tư liệu thử tự tạo cho Video thuyết minh (không có mặt người thật): ảnh hội nghị, băng rôn, công trình,
cánh đồng vẽ bằng mã, vài video ngắn, lời bình có số liệu. Dùng cho kiểm thử, tự kiểm bản đóng gói và video mẫu."""
from __future__ import annotations

import os
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont

NARRATION = """BÁO CÁO TỔNG KẾT CÔNG TÁC NĂM 2026

PHẦN I. CHĂM LO AN SINH XÃ HỘI

Năm 2026, Ủy ban Mặt trận xã đã vận động Quỹ Vì người nghèo được 129.100.000 đồng. Từ nguồn quỹ, Mặt trận trao 50 xe đạp cho học sinh khó khăn và 101 suất quà Tết trị giá 72.700.000 đồng. Ngoài ra, 60 suất quà của tỉnh được trao cho các hộ nghèo.

Mặt trận phối hợp tặng 58 suất quà cho học sinh mầm non và 30 suất quà cho học sinh tiểu học. Một hộ ở xóm Na Bán được hỗ trợ 10.000.000 đồng làm hệ thống tưới vườn chè.

PHẦN II. CÔNG TÁC BẦU CỬ VÀ TIẾP XÚC CỬ TRI

Mặt trận tổ chức 3 hội nghị hiệp thương, 19 hội nghị lấy ý kiến cử tri nơi cư trú và 8 hội nghị tiếp xúc cử tri với người ứng cử. Các nhiệm vụ trọng tâm gồm: tuyên truyền, vận động Nhân dân; chăm lo an sinh xã hội; phối hợp tổ chức bầu cử; xây dựng nông thôn mới.

Trước kỳ họp thứ hai, Mặt trận tổ chức 8 hội nghị với 450 lượt cử tri tham dự và 50 ý kiến phát biểu. Sau kỳ họp thứ hai có 1 hội nghị, 70 lượt cử tri và 36 ý kiến.

PHẦN III. XÂY DỰNG NÔNG THÔN MỚI

14/14 xóm duy trì vệ sinh môi trường định kỳ hằng tháng, với 12 đợt ra quân. Nhân dân hiến đất làm 2 km tuyến đường cây cau và 170 m tuyến đường cờ Tổ quốc. Hai tuyến đường thắp sáng trị giá 50.000.000 đồng đã hoàn thành.

Năm 2027, Mặt trận xã tiếp tục đoàn kết, đổi mới, hướng về cơ sở. Xin trân trọng cảm ơn!"""

THEMES = [("hoi_nghi", "HỘI NGHỊ TỔNG KẾT 2026", (150, 20, 26)), ("trao_qua", "TRAO QUÀ TẾT 2026", (176, 40, 30)),
          ("hoc_sinh", "TRAO XE ĐẠP CHO HỌC SINH", (30, 90, 160)), ("bau_cu", "HIỆP THƯƠNG BẦU CỬ 2026", (140, 16, 20)),
          ("cu_tri", "TIẾP XÚC CỬ TRI KỲ HỌP THỨ HAI", (120, 20, 24)), ("duong", "ĐƯỜNG CÂY CAU XÓM HỢP TIẾN", None),
          ("ve_sinh", "RA QUÂN VỆ SINH MÔI TRƯỜNG", None), ("dong_lua", "", None)]


def _font(px):
    for p in ("Montserrat-ExtraBold.ttf", "Inter-Bold.ttf", "DejaVuSans-Bold.ttf"):
        for d in _dirs():
            f = os.path.join(d, p)
            if os.path.exists(f):
                return ImageFont.truetype(f, px)
    return ImageFont.load_default()


def _dirs():
    out = []
    try:
        from . import paths
        out.append(paths.asset_path("fonts"))
    except Exception:  # noqa: BLE001
        pass
    for root, _, files in os.walk("/usr/share/fonts"):
        out.append(root)
    return out


def photo(kind: str, banner: str, color, seed: int, w=1600, h=1066) -> Image.Image:
    """Một "ảnh hiện trường" vẽ bằng mã: phòng họp có băng rôn, hàng ghế, bóng người không mặt; hoặc cảnh ngoài trời."""
    r = np.random.default_rng(seed)
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    if color is None:               # ngoài trời: trời, đồi, đường
        for y in range(h):
            k = y / h
            d.line([(0, y), (w, y)], fill=(int(120 + 100 * (1 - k)), int(170 + 60 * (1 - k)), int(220 - 40 * k)))
        for j in range(5):
            y0 = h * (0.45 + 0.1 * j)
            pts = [(x, y0 + 40 * np.sin(x / 180 + j + seed)) for x in range(0, w + 40, 40)] + [(w, h), (0, h)]
            g = int(110 + 20 * j + r.integers(-15, 15))
            d.polygon(pts, fill=(40 + 10 * j, g, 50))
        if kind in ("duong", "ve_sinh"):
            d.polygon([(w * 0.45, h * 0.55), (w * 0.55, h * 0.55), (w * 0.9, h), (w * 0.1, h)], fill=(150, 150, 140))
            for j in range(8):
                x = w * (0.2 + 0.08 * j)
                d.rectangle([x, h * 0.4, x + 10, h * 0.62], fill=(90, 70, 40))
                d.ellipse([x - 40, h * 0.32, x + 50, h * 0.44], fill=(40, 120 + j * 5, 50))
    else:                           # trong hội trường: tường, sân khấu, băng rôn đỏ
        d.rectangle([0, 0, w, h], fill=(200, 190, 170))
        d.rectangle([0, int(h * 0.62), w, h], fill=(120, 80, 50))
        d.rectangle([w * 0.08, h * 0.08, w * 0.92, h * 0.36], fill=color)
        f = _font(int(h * 0.06))
        if banner:
            tw = d.textlength(banner, font=f)
            d.text(((w - tw) / 2, h * 0.17), banner, font=f, fill=(255, 230, 120))
        for row in range(3):        # hàng người nhìn từ phía sau: đầu tròn, vai
            for j in range(9):
                cx = w * (0.08 + 0.105 * j) + r.integers(-10, 10)
                cy = h * (0.7 + 0.11 * row)
                c = tuple(int(v) for v in r.integers(30, 90, 3))
                d.ellipse([cx - 60, cy, cx + 60, cy + 120], fill=c)
                d.ellipse([cx - 28, cy - 55, cx + 28, cy + 5], fill=(25, 20, 18))
    for _ in range(int(r.integers(20, 50))):     # nhiễu cho giống ảnh chụp
        x, y = r.integers(0, w), r.integers(0, h)
        d.point((int(x), int(y)), fill=(255, 255, 255))
    a = np.asarray(im).astype(np.float32) + r.normal(0, 4, (h, w, 3))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def make_set(folder: str, n: int = 24, videos: int = 2, ffmpeg: str | None = None) -> list[str]:
    """Tạo n ảnh trong các thư mục con theo chủ đề (tên thư mục là gợi ý nội dung), kèm vài ảnh khó:
    ảnh dọc, ảnh mờ, ảnh trùng, ảnh xoay EXIF; và vài video ngắn."""
    os.makedirs(folder, exist_ok=True)
    out = []
    for k in range(n):
        kind, banner, col = THEMES[k % len(THEMES)]
        sub = os.path.join(folder, kind.replace("_", " "))
        os.makedirs(sub, exist_ok=True)
        im = photo(kind, banner, col, k)
        if k % 7 == 3:
            im = im.crop((400, 0, 1110, 1066))            # ảnh dọc
        if k % 9 == 5:
            from PIL import ImageFilter
            im = im.filter(ImageFilter.GaussianBlur(9))    # ảnh mờ
        p = os.path.join(sub, f"IMG_{k:04d}.jpg")
        if k % 11 == 6:                                  # ảnh xoay EXIF
            ex = Image.Exif()
            ex[0x0112] = 6
            im.rotate(90, expand=True).save(p, quality=88, exif=ex)
        else:
            im.save(p, quality=88)
        out.append(p)
    if n > 4:
        dup = os.path.join(os.path.dirname(out[1]), "IMG_trung.jpg")
        Image.open(out[1]).save(dup, quality=80)
        out.append(dup)
    if videos and ffmpeg:
        vdir = os.path.join(folder, "video")
        os.makedirs(vdir, exist_ok=True)
        for j in range(videos):
            p = os.path.join(vdir, f"clip_{j}.mp4")
            src = "testsrc2" if j % 2 == 0 else "smptehdbars"
            subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                            f"{src}=size=1280x720:rate=30:duration=6", "-f", "lavfi", "-i",
                            "color=c=red:size=1280x720:rate=30:duration=4",
                            "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]",
                            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", p], check=True)
            out.append(p)
    return out


def logo(path: str, text: str = "DVT") -> str:
    """Logo thử: vòng tròn và chữ, nền trong suốt."""
    s = 400
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([10, 10, s - 10, s - 10], fill=(255, 210, 80, 255), outline=(180, 20, 20, 255), width=18)
    f = _font(120)
    tw = d.textlength(text, font=f)
    d.text(((s - tw) / 2, s / 2 - 75), text, font=f, fill=(170, 10, 14, 255))
    im.save(path)
    return path
