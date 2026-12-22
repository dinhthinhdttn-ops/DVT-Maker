"""Giao diện tối kiểu phòng điều tra: nền than chì, đỏ niêm phong, vàng đèn bàn. Cỡ chữ theo pt để theo DPI."""
from __future__ import annotations

C = {"bg": "#111214", "panel": "#1a1b1f", "panel2": "#23252b", "panel3": "#2c2f36", "text": "#ecebe7",
     "muted": "#9b9a95", "border": "#33363d", "accent": "#d7263d", "accent2": "#f2b84b", "accent_text": "#ffffff",
     "hover": "#2a2c33", "danger": "#ff4d5e", "ok": "#3ccf7a", "warn": "#f2b84b", "nav": "#0c0d0f",
     "navsel": "#2a1418", "paper": "#e9e1cf"}


def qss(base_pt: float = 10.0) -> str:
    c = C
    f = base_pt
    return f"""
* {{ font-family: "Inter", "Segoe UI", "Noto Sans Symbols 2", sans-serif; font-size: {f}pt; color: {c['text']}; }}
QMainWindow, QWidget#Root, QDialog {{ background: {c['bg']}; }}
QWidget#Nav {{ background: {c['nav']}; border-right: 1px solid {c['border']}; }}
QToolButton {{ background: transparent; border: none; color: {c['accent2']}; padding: 0.2em 0.4em; }}
QToolButton:hover {{ color: #ffd27a; }}
QToolButton#NavBtn {{ border: none; border-left: 3px solid transparent; border-radius: 0; padding: 0.55em 0.9em;
    text-align: left; font-size: {f + 0.5}pt; color: {c['muted']}; }}
QToolButton#NavBtn:hover {{ background: {c['panel']}; color: {c['text']}; }}
QToolButton#NavBtn:checked {{ background: {c['navsel']}; border-left: 3px solid {c['accent']}; color: {c['text']};
    font-weight: 600; }}
QLabel#Brand {{ font-size: {f + 5}pt; font-weight: 800; letter-spacing: 2px; color: {c['text']}; }}
QLabel#BrandSub {{ font-size: {f - 1}pt; color: {c['accent2']}; letter-spacing: 1px; }}
QLabel#H1 {{ font-size: {f + 7}pt; font-weight: 800; }}
QLabel#H2 {{ font-size: {f + 2}pt; font-weight: 700; }}
QLabel#Kicker {{ color: {c['accent']}; font-weight: 700; letter-spacing: 2px; font-size: {f - 1}pt; }}
QLabel#Muted {{ color: {c['muted']}; }}
QLabel#Ok {{ color: {c['ok']}; }}
QLabel#Warn {{ color: {c['warn']}; }}
QLabel#Err {{ color: {c['danger']}; }}
QLabel#Stamp {{ color: {c['accent']}; border: 2px solid {c['accent']}; border-radius: 4px; padding: 0.1em 0.5em;
    font-weight: 800; letter-spacing: 1px; }}
QLabel#Badge {{ background: {c['panel3']}; border-radius: 9px; padding: 0.15em 0.6em; color: {c['muted']}; }}
QLabel#BadgeOn {{ background: {c['accent']}; border-radius: 9px; padding: 0.15em 0.6em; color: white; font-weight: 600; }}
QLabel#BadgeDone {{ background: #1f3a2a; border-radius: 9px; padding: 0.15em 0.6em; color: {c['ok']}; }}
QFrame#Card {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 12px; }}
QFrame#Folder {{ background: {c['panel']}; border: 1px solid {c['border']}; border-top: 3px solid {c['accent2']};
    border-radius: 10px; }}
QFrame#Folder:hover {{ border: 1px solid {c['accent2']}; border-top: 3px solid {c['accent2']}; }}
QFrame#Bar {{ background: {c['panel']}; border-top: 1px solid {c['border']}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {c['panel2']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 0.3em 0.55em; min-height: 1.5em;
    selection-background-color: {c['accent']}; selection-color: white; }}
QPlainTextEdit, QTextEdit {{ min-height: 4.2em; }}
QPlainTextEdit#LiveWriting {{ background: #0d0e10; border: 1px solid {c['accent2']}; color: #e6dcc3;
    font-family: "Courier New", "Consolas", monospace; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {c['accent2']}; }}
QComboBox::drop-down {{ border: none; width: 1.6em; }}
QComboBox QAbstractItemView {{ background: {c['panel']}; border: 1px solid {c['border']};
    selection-background-color: {c['navsel']}; selection-color: {c['text']}; }}
QPushButton {{ background: {c['panel2']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 0.35em 1em;
    min-height: 1.5em; }}
QPushButton:hover {{ background: {c['panel3']}; border: 1px solid #4a4e57; }}
QPushButton:disabled {{ color: #5d5f64; }}
QPushButton#Primary {{ background: {c['accent']}; color: white; border: none; font-weight: 700; padding: 0.55em 1.4em;
    letter-spacing: 0.5px; }}
QPushButton#Primary:hover {{ background: #ef3550; }}
QPushButton#Primary:disabled {{ background: #3a2327; color: #8a6a70; }}
QPushButton#Gold {{ background: transparent; color: {c['accent2']}; border: 1px solid {c['accent2']}; font-weight: 600; }}
QPushButton#Gold:hover {{ background: #2e2614; }}
QPushButton#Danger {{ background: transparent; color: {c['danger']}; border: 1px solid #6b2430; }}
QPushButton#Chip {{ border-radius: 1em; padding: 0.25em 0.9em; }}
QPushButton#Chip:checked {{ background: {c['accent']}; color: white; border: 1px solid {c['accent']}; }}
QToolButton#Info {{ color: {c['muted']}; padding: 0 0.2em; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 0.7em; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 0.7em; margin: 0; }}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{ background: {c['panel3']}; border-radius: 0.3em;
    min-height: 2em; min-width: 2em; }}
QScrollBar::handle:hover {{ background: {c['muted']}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; width: 0; background: none; }}
QProgressBar {{ background: {c['panel2']}; border: none; border-radius: 4px; max-height: 0.55em; text-align: center;
    color: transparent; }}
QProgressBar::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {c['accent']}, stop:1 {c['accent2']});
    border-radius: 4px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 0.95em; height: 0.95em; border: 1px solid #5a5e67; border-radius: 4px; background: {c['panel2']}; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background: {c['accent']}; border: 3px solid {c['panel2']}; outline: 1px solid {c['accent']}; }}
QCheckBox::indicator:hover {{ border-color: {c['accent2']}; }}
QTableWidget, QListWidget, QTreeWidget {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 8px;
    gridline-color: {c['border']}; alternate-background-color: #1e2024; }}
QTableWidget::item:selected, QListWidget::item:selected {{ background: {c['navsel']}; color: {c['text']}; }}
QHeaderView::section {{ background: {c['panel2']}; border: none; border-right: 1px solid {c['border']}; padding: 0.35em;
    font-weight: 600; color: {c['muted']}; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; padding: 0.5em 1em; border-bottom: 2px solid transparent; color: {c['muted']}; }}
QTabBar::tab:selected {{ border-bottom: 2px solid {c['accent']}; color: {c['text']}; font-weight: 600; }}
QToolTip {{ background: {c['panel2']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 0.4em; }}
QSlider::groove:horizontal {{ height: 0.3em; background: {c['panel3']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c['accent']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {c['accent2']}; width: 0.9em; margin: -0.32em 0; border-radius: 0.45em; }}
QSplitter::handle {{ background: {c['border']}; }}
QMenu {{ background: {c['panel']}; border: 1px solid {c['border']}; }}
QMenu::item:selected {{ background: {c['navsel']}; }}
"""
