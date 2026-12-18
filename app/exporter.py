# -*- coding: utf-8 -*-
"""导出器：在目标分辨率渲染画布并保存为 PNG/JPG。

FR-EXPORT-001~007：导出 PNG/JPG，保持目标分辨率，截断提示，命名规则。
"""
from __future__ import annotations

import os
from datetime import datetime

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter

from . import constants as C
from .models import Conversation, MomentPost, Project
from .renderer import ChatRenderer, MomentRenderer


def render_chat_to_image(project: Project, conversation: Conversation,
                         width: int, height: int) -> QImage:
    """渲染单聊/群聊到 QImage（ARGB32，目标分辨率）。"""
    img = QImage(width, height, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.white)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    r = ChatRenderer(project, conversation, width, height)
    r.selected_id = None
    r.paint(p)
    p.end()
    return img


def render_moments_to_image(project: Project, moments: list[MomentPost],
                             width: int, height: int) -> QImage:
    img = QImage(width, height, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.white)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    r = MomentRenderer(project, moments, width, height)
    r.selected_id = None
    r.paint(p)
    p.end()
    return img


def export_image(img: QImage, path: str, fmt: str = "PNG") -> bool:
    """保存图片，fmt 为 'PNG' 或 'JPG'。"""
    if fmt.upper() == "JPG":
        # JPG 不支持透明，填充白底
        out = QImage(img.size(), QImage.Format.Format_RGB32)
        out.fill(Qt.GlobalColor.white)
        painter = QPainter(out)
        painter.drawImage(0, 0, img)
        painter.end()
        return out.save(path, "JPG", 95)
    return img.save(path, fmt.upper())


def default_export_dir() -> str:
    home = os.path.expanduser("~")
    return os.path.join(home, "Documents", C.DEFAULT_EXPORT_SUBDIR)


def build_filename(base: str, ext: str) -> str:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe = "".join(c for c in base if c not in r'\/:*?"<>|').strip() or "未命名"
    return f"{safe}_{stamp}.{ext.lower()}"


def export_chat(project: Project, conversation: Conversation,
                width: int, height: int, path: str, fmt: str = "PNG") -> bool:
    img = render_chat_to_image(project, conversation, width, height)
    return export_image(img, path, fmt)


def export_moments(project: Project, moments: list[MomentPost],
                   width: int, height: int, path: str, fmt: str = "PNG") -> bool:
    img = render_moments_to_image(project, moments, width, height)
    return export_image(img, path, fmt)
