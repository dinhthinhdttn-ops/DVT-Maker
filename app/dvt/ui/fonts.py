"""Registers the bundled fonts (Inter for the interface) so the window never depends on system fonts."""
import os

# Every symbol the interface draws as text. The bundled Noto fonts cover them all (checked when the fonts are fetched).
SYMBOLS = "ⓘ▸⚠★▶■✓✕✦✨⚙⏺↻⬇−☾☀☑☐◆…·—→←↑↓📁📂📄📜📚💾🎬🎞🎙🗑🔗"
FALLBACK = ["Noto Sans Symbols 2", "Noto Sans Symbols", "Noto Emoji"]


def load_fonts() -> str:
    from PySide6.QtGui import QFontDatabase
    from .. import paths
    family = ""
    d = paths.asset_path("fonts")
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if f.lower().endswith((".ttf", ".otf")):
                i = QFontDatabase.addApplicationFont(os.path.join(d, f))
                fams = QFontDatabase.applicationFontFamilies(i) if i >= 0 else []
                if fams and fams[0].lower().startswith("inter") and not family:
                    family = fams[0]
    from PySide6.QtGui import QFont
    have = set(QFontDatabase.families())
    fb = [f for f in FALLBACK if f in have] + ["Segoe UI Symbol", "Segoe UI Emoji"]
    for base in (family or "Segoe UI", "Inter", "Segoe UI"):
        QFont.insertSubstitutions(base, fb)
    return family or "Segoe UI"


def missing_symbols(family: str) -> str:
    """Symbols that neither the interface font nor its fallbacks can draw."""
    from PySide6.QtGui import QFont, QFontMetrics
    fams = [family] + [f for f in QFont.substitutes(family)]
    ms = [QFontMetrics(QFont(f)) for f in fams]
    return "".join(c for c in SYMBOLS if not any(m.inFontUcs4(ord(c)) for m in ms))


def apply(app) -> str:
    from PySide6.QtGui import QFont
    fam = load_fonts()
    f = QFont(fam)
    f.setHintingPreference(QFont.PreferNoHinting)
    app.setFont(f)
    return fam
