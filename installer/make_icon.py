"""Vẽ biểu tượng DVT Maker (kính lúp đỏ trên nền than chì) ra installer/dvt.ico, installer/dvt.png và assets/icons/app.png."""
import os

from PIL import Image, ImageDraw

S = 256
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((8, 8, S - 8, S - 8), radius=56, fill=(24, 25, 29, 255), outline=(242, 184, 75, 255), width=6)
# tờ hồ sơ
d.rectangle((62, 54, 170, 196), fill=(233, 225, 207, 255))
for y in (82, 106, 130, 154):
    d.line((78, y, 154, y), fill=(120, 110, 95, 255), width=6)
# kính lúp
d.ellipse((112, 96, 206, 190), outline=(215, 38, 61, 255), width=18)
d.line((192, 176, 226, 212), fill=(215, 38, 61, 255), width=22)
here = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(here, "dvt.ico")
img.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
img.save(out.replace(".ico", ".png"))
icons = os.path.join(os.path.dirname(here), "assets", "icons")
os.makedirs(icons, exist_ok=True)
img.save(os.path.join(icons, "app.png"))
print(out)
