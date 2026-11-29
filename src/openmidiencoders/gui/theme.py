"""Colours and the Qt style sheet: a calm, neutral dark theme."""
import sys
from pathlib import Path

CHECK = Path(__file__).with_name("check.svg").as_posix()

# the system's own UI font; 10 pt on Windows is about 13 pt on macOS (72 vs 96 dpi points)
MAC = sys.platform == "darwin"
FONT = '".AppleSystemUIFont", "Helvetica Neue"' if MAC else '"Segoe UI"'
MONO = 'Menlo, Monaco, monospace' if MAC else '"Cascadia Mono", Consolas, monospace'
PT = (lambda n: round(n * 1.3, 1)) if MAC else (lambda n: n)
# where an app without a window lives: the notification area (Windows) or the menu bar (macOS)
TRAY = "menu bar" if MAC else "notification area"

BG = "#1b1c1f"
SURFACE = "#232428"
SURFACE_2 = "#2b2d32"
BORDER = "#34363c"
TEXT = "#e7e8ea"
MUTED = "#9a9ea6"
ACCENT = "#5b8def"
OK = "#4fb477"
WARN = "#d9a23d"
BAD = "#e5605a"
OFF = "#5d6068"

STATE_COLORS = {"ok": OK, "warn": WARN, "bad": BAD, "off": OFF}

STYLE = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-family: {FONT}; font-size: {PT(10)}pt; }}
QLabel {{ background: transparent; }}
QLabel[role="title"] {{ font-size: {PT(15)}pt; font-weight: 600; }}
QLabel[role="heading"] {{ font-size: {PT(11)}pt; font-weight: 600; }}
QLabel[role="muted"] {{ color: {MUTED}; }}
QLabel[role="hint"] {{ color: {MUTED}; font-size: {PT(9)}pt; }}
QFrame[role="card"] {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 8px; }}
QFrame[role="card"] QWidget {{ background: transparent; }}
QFrame[role="card"] QPushButton, QFrame[role="card"] QLineEdit, QFrame[role="card"] QComboBox {{ background: {SURFACE_2}; }}
QFrame[role="card"] QPushButton:pressed {{ background: {BORDER}; }}
QFrame[role="card"] QPushButton[role="primary"] {{ background: {ACCENT}; }}
QFrame[role="card"] QPushButton[role="primary"]:hover {{ background: #6c9af2; }}
QFrame[role="card"] QPushButton[role="primary"]:disabled {{ background: {SURFACE_2}; }}
QFrame[role="card"] QPushButton[role="link"] {{ background: transparent; }}
QListWidget#nav {{ background: transparent; border: none; padding: 8px 6px; outline: 0; }}
QListWidget#nav::item {{ padding: 8px 12px; border-radius: 6px; margin: 1px 0; color: {MUTED}; }}
QListWidget#nav::item:selected {{ background: {SURFACE_2}; color: {TEXT}; }}
QListWidget#nav::item:hover:!selected {{ background: {SURFACE_2}; }}
QPushButton {{ background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 6px; padding: 6px 14px; }}
QPushButton:hover {{ border-color: #4a4d55; }}
QPushButton:pressed {{ background: {BORDER}; }}
QPushButton:disabled {{ color: {OFF}; border-color: {SURFACE_2}; }}
QPushButton[role="primary"] {{ background: {ACCENT}; border-color: {ACCENT}; color: white; font-weight: 600; }}
QPushButton[role="primary"]:hover {{ background: #6c9af2; }}
QPushButton[role="primary"]:disabled {{ background: {SURFACE_2}; border-color: {BORDER}; color: {OFF}; }}
QPushButton[role="link"] {{ background: transparent; border: none; color: {ACCENT}; padding: 2px 4px; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 6px; padding: 5px 8px; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
QLineEdit[readOnly="true"] {{ color: {MUTED}; font-family: {MONO}; }}
QComboBox QAbstractItemView {{ background: {SURFACE_2}; border: 1px solid {BORDER}; selection-background-color: {ACCENT}; }}
QTableWidget, QListWidget, QTreeWidget, QPlainTextEdit {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 6px; }}
QTableWidget {{ gridline-color: {BORDER}; selection-background-color: #34415c; }}
QTableWidget QWidget {{ background: transparent; }}
QTableWidget::item {{ padding: 0 8px; }}
QStatusBar::item {{ border: none; }}
QHeaderView::section {{ background: {SURFACE}; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER}; padding: 6px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid #4a4d55; background: {SURFACE_2}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url("{CHECK}"); }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 5px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QToolTip {{ background: {SURFACE_2}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px; }}
"""
