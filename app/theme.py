# -*- coding: utf-8 -*-
"""主题系统：亮色/暗色模式，提供应用 chrome 的 QSS 样式与配色。

注意：聊天画布内部配色由 constants.DEFAULT_COLORS 控制（与 app chrome 解耦）。
"""
from typing import cast

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from . import constants as C

# 应用 chrome 配色
LIGHT = {
    "window": "#F7F7F7",
    "window_text": "#181818",
    "base": "#FFFFFF",
    "alternate_base": "#F2F2F2",
    "text": "#181818",
    "button": "#E9E9E9",
    "button_text": "#181818",
    "highlight": "#07C160",       # 微信绿作主题色
    "highlight_text": "#FFFFFF",
    "border": "#D6D6D6",
    "panel": "#FBFBFB",
    "toolbar": "#EFEFEF",
    "tab": "#EDEDED",
    "placeholder": "#9A9A9A",
    "accent": "#07C160",
    "accent_hover": "#06AD56",
    "danger": "#FA5151",
    "shadow": "rgba(0,0,0,0.08)",
}

DARK = {
    "window": "#1E1E1E",
    "window_text": "#E6E6E6",
    "base": "#262626",
    "alternate_base": "#222222",
    "text": "#E6E6E6",
    "button": "#2E2E2E",
    "button_text": "#E6E6E6",
    "highlight": "#1AAD5C",
    "highlight_text": "#FFFFFF",
    "border": "#3A3A3A",
    "panel": "#232323",
    "toolbar": "#262626",
    "tab": "#1B1B1B",
    "placeholder": "#7A7A7A",
    "accent": "#1AAD5C",
    "accent_hover": "#26BD68",
    "danger": "#FF6B6B",
    "shadow": "rgba(0,0,0,0.4)",
}


def palette(theme: str) -> dict:
    return DARK if theme == C.THEME_DARK else LIGHT


def apply_theme(theme: str) -> dict:
    """设置 QApplication 的 QPalette 与全局 QSS，返回当前色板。"""
    app = cast(QApplication, QApplication.instance())
    if app is None:
        return LIGHT
    p = palette(theme)
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(p["window"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(p["window_text"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(p["base"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(p["alternate_base"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(p["text"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(p["button"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(p["button_text"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(p["highlight"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(p["highlight_text"]))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(p["base"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(p["text"]))
    app.setPalette(pal)

    qss = _qss(p)
    app.setStyleSheet(qss)
    return p


def _qss(p: dict) -> str:
    return f"""
    QWidget {{ color: {p['window_text']}; background: {p['window']}; }}
    QToolBar {{ background: {p['toolbar']}; border: none; border-bottom: 1px solid {p['border']}; spacing: 4px; padding: 4px; }}
    QToolBar QToolButton {{ padding: 6px 10px; border-radius: 6px; background: transparent; }}
    QToolBar QToolButton:hover {{ background: {p['alternate_base']}; }}
    QToolBar QToolButton:checked {{ background: {p['highlight']}; color: {p['highlight_text']}; }}
    QStatusBar {{ background: {p['toolbar']}; border-top: 1px solid {p['border']}; color: {p['placeholder']}; }}
    QTabWidget::pane {{ border: none; }}
    QTabBar::tab {{ background: {p['tab']}; color: {p['window_text']}; padding: 8px 14px; border-radius: 6px; margin: 2px; }}
    QTabBar::tab:selected {{ background: {p['highlight']}; color: {p['highlight_text']}; }}
    QListWidget {{ background: {p['base']}; border: 1px solid {p['border']}; border-radius: 6px; outline: none; }}
    QListWidget::item {{ padding: 8px 10px; border-bottom: 1px solid {p['alternate_base']}; }}
    QListWidget::item:selected {{ background: {p['highlight']}; color: {p['highlight_text']}; }}
    QListWidget::item:hover {{ background: {p['alternate_base']}; }}
    QTreeWidget {{ background: {p['base']}; border: 1px solid {p['border']}; border-radius: 6px; outline: none; }}
    QTreeWidget::item {{ padding: 4px; }}
    QTreeWidget::item:selected {{ background: {p['highlight']}; color: {p['highlight_text']}; }}
    QPushButton {{ background: {p['button']}; border: 1px solid {p['border']}; border-radius: 6px; padding: 6px 14px; color: {p['button_text']}; }}
    QPushButton:hover {{ background: {p['alternate_base']}; border-color: {p['highlight']}; }}
    QPushButton:pressed {{ background: {p['highlight']}; color: {p['highlight_text']}; }}
    QPushButton[accent="true"] {{ background: {p['highlight']}; color: {p['highlight_text']}; border: none; }}
    QPushButton[accent="true"]:hover {{ background: {p['accent_hover']}; }}
    QPushButton[danger="true"] {{ color: {p['danger']}; border-color: {p['danger']}; }}
    QLineEdit, QPlainTextEdit, QSpinBox, QComboBox, QDoubleSpinBox {{
        background: {p['base']}; border: 1px solid {p['border']}; border-radius: 6px;
        padding: 5px 8px; color: {p['text']}; selection-background-color: {p['highlight']};
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus, QDoubleSpinBox:focus {{
        border-color: {p['highlight']};
    }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox QAbstractItemView {{ background: {p['base']}; border: 1px solid {p['border']}; selection-background-color: {p['highlight']}; outline: none; }}
    QGroupBox {{ border: 1px solid {p['border']}; border-radius: 6px; margin-top: 10px; padding-top: 10px; font-weight: 600; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {p['border']}; border-radius: 4px; min-height: 30px; }}
    QScrollBar::handle:vertical:hover {{ background: {p['placeholder']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
    QScrollBar::handle:horizontal {{ background: {p['border']}; border-radius: 4px; min-width: 30px; }}
    QMenu {{ background: {p['base']}; border: 1px solid {p['border']}; }}
    QMenu::item {{ padding: 6px 24px; }}
    QMenu::item:selected {{ background: {p['highlight']}; color: {p['highlight_text']}; }}
    QLabel {{ background: transparent; }}
    QSplitter::handle {{ background: {p['border']}; }}
    QSplitter::handle:hover {{ background: {p['highlight']}; }}
    QCheckBox {{ background: transparent; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {p['border']}; background: {p['base']}; }}
    QCheckBox::indicator:checked {{ background: {p['highlight']}; border-color: {p['highlight']}; image: none; }}
    QColorDialog {{ background: {p['window']}; }}
    """
