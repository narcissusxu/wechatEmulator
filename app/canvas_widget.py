# -*- coding: utf-8 -*-
"""画布控件：等比缩放显示渲染结果，支持点击选择与缩放。

画布内部以目标分辨率渲染，按 zoom 因子缩放显示到控件。
点击坐标按逆缩放映射到画布坐标，命中消息区域实现选择。
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QScrollArea, QWidget

from . import constants as C
from .models import Conversation, MomentPost, Project
from .renderer import ChatRenderer, MomentRenderer, clear_image_cache


class CanvasWidget(QWidget):
    """实际绘制画布的控件"""
    message_selected = Signal(str)      # 消息/朋友圈 id
    background_clicked = Signal()        # 点击空白
    overflow_changed = Signal(bool)

    def __init__(self, project: Project, parent=None):
        super().__init__(parent)
        self.project = project
        self._conversation: Conversation | None = None
        self._moments: list[MomentPost] | None = None
        self._mode = "chat"        # "chat" / "moments"
        self._zoom = 0.3           # 显示缩放
        self._fit = True           # 自适应
        self._cache: QPixmap | None = None
        self.setMouseTracking(True)
        self.setAutoFillBackground(True)
        self.setMinimumSize(320, 600)

    # ---- 设置内容 ----
    def set_conversation(self, conv: Conversation | None):
        self._conversation = conv
        self._moments = None
        self._mode = "chat"
        self._cache = None
        clear_image_cache()
        self.update_geometry()
        self.update()

    def set_moments(self, moments: list[MomentPost]):
        self._moments = moments
        self._conversation = None
        self._mode = "moments"
        self._cache = None
        clear_image_cache()
        self.update_geometry()
        self.update()

    def set_project(self, project: Project):
        self.project = project
        self._cache = None
        self.update()

    @property
    def resolution(self) -> tuple[int, int]:
        key = self.project.settings.resolution
        return C.RESOLUTIONS.get(key, (1080, 2376))

    @property
    def canvas_size(self) -> QSize:
        w, h = self.resolution
        return QSize(w, h)

    # ---- 缩放 ----
    def set_zoom(self, z: float):
        self._fit = False
        self._zoom = max(0.05, min(4.0, z))
        self.update_geometry()

    def fit_to_view(self, view_w: int, view_h: int):
        self._fit = True
        cw, ch = self.resolution
        z = min(view_w / cw, view_h / ch)
        self._zoom = max(0.05, z)
        self.update_geometry()

    def zoom_in(self):
        self.set_zoom(self._zoom * 1.15)

    def zoom_out(self):
        self.set_zoom(self._zoom / 1.15)

    @property
    def zoom(self) -> float:
        return self._zoom

    def update_geometry(self):
        cw, ch = self.resolution
        w = max(1, int(cw * self._zoom))
        h = max(1, int(ch * self._zoom))
        self.resize(w, h)

    # ---- 渲染 ----
    def _renderer(self):
        w, h = self.resolution
        if self._mode == "moments" and self._moments is not None:
            return MomentRenderer(self.project, self._moments, w, h)
        if self._conversation is not None:
            return ChatRenderer(self.project, self._conversation, w, h)
        return None

    def _selected_id(self) -> str | None:
        return getattr(self, "_selected", None)

    def set_selected(self, mid: str | None):
        self._selected = mid
        r = self._renderer()
        if r:
            r.selected_id = mid
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        # 画布外背景
        pal = self.palette()
        p.fillRect(self.rect(), pal.window())
        if self._conversation is None and self._moments is None:
            self._draw_empty(p)
            return
        r = self._renderer()
        if r is None:
            return
        r.selected_id = self._selected_id()
        # 渲染到全分辨率 pixmap 缓存
        w, h = self.resolution
        if self._cache is None or self._cache.size() != QSize(w, h):
            self._cache = QPixmap(w, h)
            self._cache.fill(Qt.GlobalColor.transparent)
            painter2 = QPainter(self._cache)
            painter2.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter2.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
            painter2.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            r.paint(painter2)
            painter2.end()
            layout = r.layout()
            self.overflow_changed.emit(layout.overflow)
        # 缩放绘制
        p.drawPixmap(QRectF(0, 0, self.width(), self.height()), self._cache,
                     QRectF(0, 0, w, h))
        # 溢出提示
        layout = r.layout()
        if layout.overflow:
            self._draw_overflow_banner(p, layout)

    def _draw_empty(self, p: QPainter):
        p.setPen(self.palette().placeholderText().color())
        font = QFont()
        font.setPointSize(11)
        p.setFont(font)
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                   "左侧选择或新建会话/朋友圈以开始编辑")

    def _draw_overflow_banner(self, p: QPainter, layout):
        banner = QRectF(0, self.height() - 40, self.width(), 40)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(250, 80, 80, 220))
        p.drawRect(banner)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(banner, Qt.AlignmentFlag.AlignCenter,
                   f"内容超出画布（{int(layout.content_height)} > {self.resolution[1]}），导出将被截断")

    def _invalidate_cache(self):
        self._cache = None
        self.update()

    # ---- 鼠标 ----
    def mousePressEvent(self, event: QMouseEvent):
        if (self._conversation is None and self._moments is None) or event.button() != Qt.MouseButton.LeftButton:
            return
        r = self._renderer()
        if r is None:
            return
        layout = r.layout()
        wp = self._to_canvas(event.position())
        hit = None
        for region in layout.regions:
            if region.rect.contains(wp):
                hit = region
                break
        if hit:
            self.set_selected(hit.msg_id)
            self.message_selected.emit(hit.msg_id)
        else:
            self.set_selected(None)
            self.background_clicked.emit()
        if (self._conversation is None and self._moments is None) or event.button() != Qt.MouseButton.LeftButton:
            return
        r = self._renderer()
        if r is None:
            return
        layout = r.layout()
        wp = self._to_canvas(event.position())
        hit = None
        for region in layout.regions:
            if region.rect.contains(wp):
                hit = region
                break
        if hit:
            self.set_selected(hit.msg_id)
            self.message_selected.emit(hit.msg_id)
        else:
            self.set_selected(None)
            self.background_clicked.emit()

    def _to_canvas(self, pos: QPointF) -> QPointF:
        cw, ch = self.resolution
        return QPointF(pos.x() / self.width() * cw, pos.y() / self.height() * ch)

    def refresh(self):
        """外部数据变更后调用，清缓存重绘。"""
        self._cache = None
        self.update()


class CanvasScrollArea(QScrollArea):
    """带滚动条的画布容器，负责 fit-to-view。"""

    def __init__(self, canvas: CanvasWidget, parent=None):
        super().__init__(parent)
        self.canvas = canvas
        self.setWidget(canvas)
        self.setWidgetResizable(False)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setBackgroundRole(canvas.backgroundRole())

    def resizeEvent(self, arg__1):
        super().resizeEvent(arg__1)
        if self.canvas._fit:
            self.canvas.fit_to_view(self.viewport().width() - 24,
                                    self.viewport().height() - 24)
