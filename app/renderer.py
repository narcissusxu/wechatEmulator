# -*- coding: utf-8 -*-
"""核心渲染器：使用 QPainter 在目标分辨率上绘制聊天/朋友圈画布。

设计要点：
- 以 1080 宽为基准，按 target_width/1080 缩放所有尺寸，保证多分辨率比例一致。
- layout() 计算所有元素位置，返回命中区域用于点击选择。
- paint() 实际绘制；同一套布局保证所见即所得导出。
- 图片缓存避免重复解码。
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QImage, QLinearGradient, QPainter,
    QPainterPath, QPixmap, QPolygonF, QRadialGradient,
)

from . import constants as C
from .models import (
    Background, BubbleStyle, Character, Conversation, Message,
    MomentPost, Project,
)


# ---------------- 图片缓存 ----------------
_pm_cache: dict[str, QPixmap] = {}


def _load_pixmap(path: str) -> QPixmap | None:
    if not path:
        return None
    try:
        path = os.path.normpath(path)
        if path in _pm_cache:
            return _pm_cache[path]
        if not os.path.exists(path):
            return None
        pm = QPixmap(path)
        if pm.isNull():
            return None
        _pm_cache[path] = pm
        return pm
    except Exception:
        return None


def clear_image_cache():
    _pm_cache.clear()


def _square_crop_and_scale(src: QPixmap, size: int) -> QPixmap:
    """将图片居中裁剪为正方形，再平滑缩放到指定尺寸。

    规则：
    - 以较短边为基准，从原图中心裁剪出最大正方形区域（不拉伸、不缩放裁剪）
    - 再以 KeepAspectRatio 平滑缩放到目标 size×size
    - 宽图裁掉左右两边，高图裁掉上下两边，始终保留中心内容
    """
    w, h = src.width(), src.height()
    if w <= 0 or h <= 0:
        return src
    side = min(w, h)
    x = (w - side) // 2
    y = (h - side) // 2
    cropped = src.copy(x, y, side, side)
    scaled = cropped.scaled(size, size,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation)
    return scaled


def _avatar_pixmap(character: Character | None, size: int) -> QPixmap:
    """获取角色头像；无图则生成默认头像（昵称首字 + 随机底色）。

    头像采用居中裁剪成正方形 + 平滑缩放，不拉伸原图。
    """
    if character and character.avatar:
        pm = _load_pixmap(character.avatar)
        if pm and not pm.isNull():
            return _square_crop_and_scale(pm, size)
    # 默认头像
    name = character.name if character else "?"
    ch = name[0] if name else "?"
    color = _color_from_name(name)
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawRoundedRect(0, 0, size, size, size * 0.18, size * 0.18)
    p.setPen(QColor("#FFFFFF"))
    font = QFont(C.DEFAULT_FONT_FAMILY)
    font.setPixelSize(int(size * 0.5))
    font.setBold(True)
    p.setFont(font)
    p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, ch)
    p.end()
    return pm


def _color_from_name(name: str) -> str:
    palette = ["#7BB7E6", "#F2A640", "#6FC58A", "#E66B7B", "#9D7BE6",
               "#E6874F", "#4FB8C9", "#C9A0DC", "#B5C0D0", "#E0B064"]
    h = int(hashlib.md5(name.encode("utf-8")).hexdigest(), 16) if name else 0
    return palette[h % len(palette)]


@dataclass
class HitRegion:
    msg_id: str
    rect: QRectF
    kind: str = "message"   # message/timestamp/system


@dataclass
class LayoutResult:
    regions: list[HitRegion] = field(default_factory=list)
    content_height: float = 0.0
    overflow: bool = False


class ChatRenderer:
    """聊天会话渲染器"""

    def __init__(self, project: Project, conversation: Conversation,
                 width: int, height: int):
        self.project = project
        self.conv = conversation
        self.w = width
        self.h = height
        self.scale = width / 1080.0
        self._layout: LayoutResult | None = None
        self.selected_id: str | None = None

    # ---- 尺寸（缩放后） ----
    @property
    def avatar_size(self) -> float:
        return C.AVATAR_SIZE * self.scale

    @property
    def header_h(self) -> float:
        return C.HEADER_HEIGHT * self.scale

    @property
    def margin_x(self) -> float:
        return 24 * self.scale

    @property
    def bubble_avatar_gap(self) -> float:
        return C.BUBBLE_AVATAR_GAP * self.scale

    @property
    def msg_gap(self) -> float:
        return C.MESSAGE_GAP * self.scale

    def font(self, size_pt: float, weight: int = C.DEFAULT_FONT_WEIGHT) -> QFont:
        f = QFont(C.DEFAULT_FONT_FAMILY)
        f.setPixelSize(int(size_pt * self.scale))
        f.setWeight(QFont.Weight(weight))
        return f

    def resolve_sender(self, msg: Message) -> Character | None:
        return self.project.get_character(msg.senderId)

    # ---- 布局 ----
    def layout(self) -> LayoutResult:
        if self._layout is not None:
            return self._layout
        res = LayoutResult()
        y = self.header_h + self.msg_gap
        for msg in self.conv.messages:
            rect = self._measure_message(msg, y)
            if rect is None:
                continue
            kind = "message"
            if msg.type in (C.MSG_TIMESTAMP, C.MSG_SYSTEM):
                kind = msg.type
            res.regions.append(HitRegion(msg.id, rect, kind))
            y = rect.bottom() + self.msg_gap
        res.content_height = y
        res.overflow = y > self.h
        self._layout = res
        return res

    def _measure_message(self, msg: Message, y: float) -> QRectF | None:
        if msg.type in (C.MSG_TIMESTAMP, C.MSG_SYSTEM):
            text = msg.content or ("" if msg.type == C.MSG_TIMESTAMP else "")
            font = self.font(24 if msg.type == C.MSG_TIMESTAMP else 24)
            fm = QFontMetrics(font)
            tw = fm.horizontalAdvance(text)
            th = fm.height()
            w = min(tw + 80 * self.scale, self.w - 200 * self.scale)
            rect = QRectF((self.w - w) / 2, y, w, th + 16 * self.scale)
            return rect

        # 文本/语音消息
        sender = self.resolve_sender(msg)
        is_right = msg.side == "right"
        av = self.avatar_size
        gap = self.bubble_avatar_gap
        mx = self.margin_x

        # 群聊昵称高度
        nick_h = 0.0
        show_nick = (self.conv.type == C.CHAT_GROUP and msg.showNickname
                     and not is_right and sender is not None)
        if show_nick:
            nick_h = self.font(24).pixelSize() * 1.3

        bubble_rect, extra_h = self._measure_bubble(msg, sender, is_right)
        total_h = nick_h + bubble_rect.height() + extra_h
        # 头像 y
        if show_nick:
            avatar_y = y + nick_h
        else:
            avatar_y = y + (total_h - av) / 2

        if is_right:
            avatar_x = self.w - mx - av
            bubble_x = avatar_x - gap - bubble_rect.width()
        else:
            avatar_x = mx
            bubble_x = avatar_x + av + gap
        bubble_rect.moveLeft(bubble_x)
        rect = QRectF(mx, y, self.w - 2 * mx, total_h)
        return rect

    def _measure_bubble(self, msg: Message, sender: Character | None,
                        is_right: bool) -> tuple[QRectF, float]:
        """返回 (气泡矩形, 额外高度如语音转文字)。"""
        if msg.type == C.MSG_VOICE:
            return self._measure_voice(msg, is_right)
        if msg.type == C.MSG_IMAGE:
            return self._measure_image(msg, is_right)
        if msg.type == C.MSG_TRANSFER:
            return self._measure_transfer(msg, is_right)

        # 文本
        style = self._style(msg, sender, is_right)
        font = self.font(style.fontSize, style.fontWeight)
        fm = QFontMetrics(font)
        max_w = self.w - 2 * self.margin_x - 2 * self.avatar_size - 2 * self.bubble_avatar_gap
        max_w = min(max_w, self.w * 0.6)
        text = msg.content or ""
        # 计算换行
        opt = (Qt.TextFlag.TextWrapAnywhere)
        lines: list[str] = []
        for para in text.split("\n"):
            if para == "":
                lines.append("")
                continue
            cur = ""
            for ch in para:
                test = cur + ch
                if fm.horizontalAdvance(test) > max_w - 2 * style.padding * self.scale and cur:
                    lines.append(cur)
                    cur = ch
                else:
                    cur = test
            lines.append(cur)
        if not lines:
            lines = [""]
        line_h = fm.lineSpacing() * style.lineHeight
        text_h = line_h * len(lines)
        pad = style.padding * self.scale
        bw = max(fm.horizontalAdvance(max(lines, key=len)) if lines else 0, 60 * self.scale)
        bw += 2 * pad
        bw = min(bw, max_w)
        bh = text_h + 2 * pad
        return QRectF(0, 0, bw, bh), 0.0

    def _measure_voice(self, msg: Message, is_right: bool) -> tuple[QRectF, float]:
        style = self._style(msg, None, is_right)
        pad = style.padding * self.scale
        dur = max(C.MIN_VOICE_SECONDS, min(C.MAX_VOICE_SECONDS, msg.voiceDuration or 1))
        # 长度随秒数：最小 180，最大 560（基准 1080）
        base_min, base_max = 180, 560
        frac = (dur - 1) / (C.MAX_VOICE_SECONDS - 1)
        bw = (base_min + (base_max - base_min) * frac) * self.scale
        bw = max(bw, 180 * self.scale)
        bh = 72 * self.scale
        extra = 0.0
        if msg.showVoiceText and msg.voiceText:
            font = self.font(22)
            fm = QFontMetrics(font)
            max_w = bw + 60 * self.scale
            text_w = min(fm.horizontalAdvance(msg.voiceText), max_w)
            text_lines = self._wrap_text(msg.voiceText, fm, max_w)
            extra = (fm.lineSpacing() * len(text_lines)) + 14 * self.scale
        return QRectF(0, 0, bw, bh), extra

    def _measure_image(self, msg: Message, is_right: bool) -> tuple[QRectF, float]:
        """图片消息：按原图比例缩放到合理尺寸（不超出最大宽高）。"""
        max_w = C.MSG_IMAGE_MAX_W * self.scale
        min_w = C.MSG_IMAGE_MIN_W * self.scale
        # 默认方形占位
        bw, bh = min_w, min_w
        pm = _load_pixmap(msg.imagePath) if msg.imagePath else None
        if pm and not pm.isNull():
            ow, oh = pm.width(), pm.height()
            if ow > 0 and oh > 0:
                # 按宽度缩放，保留比例
                target_w = min(max_w, max(min_w, ow * self.scale * 0.5))
                # 控制原图尺寸不超过 max_w 像素，再按 scale 显示
                ratio = oh / ow
                target_h = target_w * ratio
                # 限制最大高度避免占满画布
                max_h = 720 * self.scale
                if target_h > max_h:
                    target_h = max_h
                    target_w = target_h / ratio
                bw, bh = target_w, target_h
        return QRectF(0, 0, bw, bh), 0.0

    def _measure_transfer(self, msg: Message, is_right: bool) -> tuple[QRectF, float]:
        """转账消息：固定尺寸卡片。"""
        bw = C.TRANSFER_CARD_W * self.scale
        bh = C.TRANSFER_CARD_H * self.scale
        return QRectF(0, 0, bw, bh), 0.0

    def _style(self, msg: Message, sender: Character | None, is_right: bool) -> BubbleStyle:
        s = BubbleStyle(
            borderRadius=msg.bubbleStyle.borderRadius or C.DEFAULT_BUBBLE_RADIUS,
            padding=msg.bubbleStyle.padding or C.DEFAULT_BUBBLE_PADDING,
            fontSize=msg.bubbleStyle.fontSize or C.DEFAULT_FONT_SIZE,
            lineHeight=msg.bubbleStyle.lineHeight or C.DEFAULT_LINE_HEIGHT,
            fontWeight=msg.bubbleStyle.fontWeight or C.DEFAULT_FONT_WEIGHT,
        )
        if msg.bubbleStyle.bubbleColor:
            s.bubbleColor = msg.bubbleStyle.bubbleColor
        elif is_right:
            s.bubbleColor = self.conv.rightBubbleColor
        elif sender and sender.defaultBubbleColor:
            s.bubbleColor = sender.defaultBubbleColor
        else:
            s.bubbleColor = self.conv.leftBubbleColor

        if msg.bubbleStyle.fontColor:
            s.fontColor = msg.bubbleStyle.fontColor
        elif is_right:
            s.fontColor = self.conv.rightFontColor
        elif sender and sender.defaultFontColor:
            s.fontColor = sender.defaultFontColor
        else:
            s.fontColor = self.conv.leftFontColor
        return s

    def _wrap_text(self, text: str, fm: QFontMetrics, max_w: float) -> list[str]:
        lines = []
        for para in text.split("\n"):
            if para == "":
                lines.append("")
                continue
            cur = ""
            for ch in para:
                test = cur + ch
                if fm.horizontalAdvance(test) > max_w and cur:
                    lines.append(cur)
                    cur = ch
                else:
                    cur = test
            lines.append(cur)
        return lines or [""]

    # ---- 绘制 ----
    def paint(self, p: QPainter):
        self._draw_background(p)
        self._draw_header(p)
        layout = self.layout()
        for region in layout.regions:
            msg = self._find_msg(region.msg_id)
            if msg is None:
                continue
            if msg.type == C.MSG_TIMESTAMP:
                self._draw_center_text(p, msg.content, region.rect,
                                       C.DEFAULT_COLORS["timestamp"], 24)
            elif msg.type == C.MSG_SYSTEM:
                self._draw_center_text(p, msg.content, region.rect,
                                       C.DEFAULT_COLORS["system"], 24)
            else:
                self._draw_message(p, msg, region.rect)
            if region.msg_id == self.selected_id:
                self._draw_selection(p, region.rect)

    def _find_msg(self, mid: str) -> Message | None:
        for m in self.conv.messages:
            if m.id == mid:
                return m
        return None

    def _draw_background(self, p: QPainter):
        bg = self.conv.background
        # 先填充底色
        p.fillRect(QRectF(0, 0, self.w, self.h), QColor(bg.color or C.DEFAULT_COLORS["chat_bg"]))
        if bg.type == C.BG_IMAGE and bg.imagePath:
            pm = _load_pixmap(bg.imagePath)
            if pm and not pm.isNull():
                pm2 = pm
                if bg.brightness != 100:
                    img = pm.toImage()
                    factor = bg.brightness / 100.0
                    if factor < 1.0:
                        # 变暗
                        img2 = QImage(img.size(), QImage.Format.Format_ARGB32)
                        painter2 = QPainter(img2)
                        painter2.fillRect(img.rect(), QColor(0, 0, 0, int((1 - factor) * 255)))
                        painter2.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
                        painter2.drawImage(0, 0, img)
                        painter2.end()
                        pm2 = QPixmap.fromImage(img2)
                self._draw_bg_image(p, pm2, bg.displayMode)

    def _draw_bg_image(self, p: QPainter, pm: QPixmap, mode: str):
        target = QRectF(0, 0, self.w, self.h)
        if mode == C.BG_STRETCH:
            p.drawPixmap(target.toRect(), pm)
        elif mode == C.BG_TILE:
            sw, sh = pm.width(), pm.height()
            x = 0
            while x < self.w:
                y = 0
                while y < self.h:
                    p.drawPixmap(QRectF(x, y, sw, sh), pm, QRectF(0, 0, sw, sh))
                    y += sh
                x += sw
        elif mode == C.BG_CENTER:
            sw = min(pm.width(), self.w)
            sh = min(pm.height(), self.h)
            p.drawPixmap(QRectF((self.w - sw) / 2, (self.h - sh) / 2, sw, sh), pm,
                         QRectF(0, 0, pm.width(), pm.height()))
        elif mode == C.BG_BLUR:
            scaled = pm.scaled(int(self.w * 0.2), int(self.h * 0.2),
                               Qt.AspectRatioMode.IgnoreAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap(target.toRect(), scaled)

    def _draw_header(self, p: QPainter):
        rect = QRectF(0, 0, self.w, self.header_h)
        p.fillRect(rect, QColor(C.DEFAULT_COLORS["header_bg"]))
        # 底部分隔线
        p.setPen(QColor(C.DEFAULT_COLORS["chat_bg"]).darker(108))
        p.drawLine(QPointF(0, rect.bottom()), QPointF(self.w, rect.bottom()))
        # 返回箭头
        av = 28 * self.scale
        ax = self.margin_x
        ay = rect.center().y()
        p.setPen(QPen_(C.DEFAULT_COLORS["header_font"], 3 * self.scale))
        p.drawLine(QPointF(ax, ay), QPointF(ax + av, ay - av * 0.7))
        p.drawLine(QPointF(ax, ay), QPointF(ax + av, ay + av * 0.7))
        # 标题
        title = self.conv.title or ""
        if self.conv.type == C.CHAT_GROUP:
            cnt = self.conv.groupMemberCount or len(self.conv.participantIds) or 0
            if cnt:
                title = f"{title}({cnt})"
        font = self.font(C.HEADER_TITLE_FONT, 500)
        p.setFont(font)
        p.setPen(QColor(C.DEFAULT_COLORS["header_font"]))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, title)
        # 右上三点
        p.setPen(QPen_(C.DEFAULT_COLORS["header_font"], 4 * self.scale))
        tx = self.w - self.margin_x - 20 * self.scale
        ty = rect.center().y()
        for i in range(3):
            p.drawPoint(QPointF(tx, ty - 14 * self.scale + i * 14 * self.scale))

    def _draw_center_text(self, p: QPainter, text: str, rect: QRectF,
                          color: str, font_size: float):
        font = self.font(font_size)
        p.setFont(font)
        p.setPen(QColor(color))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_message(self, p: QPainter, msg: Message, rect: QRectF):
        sender = self.resolve_sender(msg)
        is_right = msg.side == "right"
        av = self.avatar_size
        gap = self.bubble_avatar_gap
        mx = self.margin_x
        show_nick = (self.conv.type == C.CHAT_GROUP and msg.showNickname
                     and not is_right and sender is not None)

        # 测量气泡
        bubble_rect, extra_h = self._measure_bubble(msg, sender, is_right)
        nick_h = 0.0
        if show_nick:
            nick_h = self.font(24).pixelSize() * 1.3
        if show_nick:
            avatar_y = rect.top() + nick_h
        else:
            avatar_y = rect.top() + (rect.height() - av) / 2
        if is_right:
            avatar_x = self.w - mx - av
            bubble_x = avatar_x - gap - bubble_rect.width()
        else:
            avatar_x = mx
            bubble_x = avatar_x + av + gap
        bubble_rect.moveTop(rect.top() + nick_h)
        bubble_rect.moveLeft(bubble_x)

        # 头像
        # 单聊：两侧都显示头像；群聊：右侧（我）的头像按 rightShowAvatar 配置决定是否显示
        if self.conv.type == C.CHAT_SINGLE:
            show_av = msg.showAvatar
        else:
            show_av = msg.showAvatar and (not is_right or self.conv.rightShowAvatar)
        if show_av and sender is not None:
            pm = _avatar_pixmap(sender, int(av))
            p.save()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(C.DEFAULT_COLORS["header_bg"]))
            p.drawRoundedRect(QRectF(avatar_x, avatar_y, av, av),
                              av * 0.18, av * 0.18)
            p.drawRoundedRect(QRectF(avatar_x, avatar_y, av, av),
                              av * 0.18, av * 0.18)
            if pm and not pm.isNull():
                p.drawPixmap(QRectF(avatar_x, avatar_y, av, av), pm,
                             QRectF(0, 0, pm.width(), pm.height()))
            p.restore()

        # 昵称
        if show_nick and sender:
            font = self.font(24)
            p.setFont(font)
            p.setPen(QColor(C.DEFAULT_COLORS["nickname_font"]))
            p.drawText(QRectF(bubble_x, rect.top(), bubble_rect.width(), nick_h),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       sender.name)

        # 绘制气泡内容
        if msg.type == C.MSG_VOICE:
            self._draw_voice(p, msg, bubble_rect, extra_h, is_right)
        elif msg.type == C.MSG_IMAGE:
            self._draw_image_message(p, msg, bubble_rect)
        elif msg.type == C.MSG_TRANSFER:
            self._draw_transfer_message(p, msg, bubble_rect, is_right)
        else:
            self._draw_text_bubble(p, msg, bubble_rect, sender, is_right)

    def _draw_text_bubble(self, p: QPainter, msg: Message, rect: QRectF,
                          sender: Character | None, is_right: bool):
        style = self._style(msg, sender, is_right)
        # 气泡背景 + 尾巴
        self._draw_bubble_shape(p, rect, style.bubbleColor, is_right)
        font = self.font(style.fontSize, style.fontWeight)
        p.setFont(font)
        p.setPen(QColor(style.fontColor))
        pad = style.padding * self.scale
        text_rect = rect.adjusted(pad, pad, -pad, -pad)
        p.drawText(text_rect,
                   int(Qt.TextFlag.TextWrapAnywhere) | int(Qt.AlignmentFlag.AlignTop),
                   msg.content)

    def _draw_bubble_shape(self, p: QPainter, rect: QRectF, color: str, is_right: bool):
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = 12 * self.scale
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawRoundedRect(rect, r, r)
        # 小尾巴
        tail = 10 * self.scale
        cy = rect.center().y()
        if is_right:
            poly = QPolygonF([
                QPointF(rect.right(), cy - tail),
                QPointF(rect.right() + tail, cy),
                QPointF(rect.right(), cy + tail),
            ])
        else:
            poly = QPolygonF([
                QPointF(rect.left(), cy - tail),
                QPointF(rect.left() - tail, cy),
                QPointF(rect.left(), cy + tail),
            ])
        p.drawPolygon(poly)
        p.restore()

    def _draw_voice(self, p: QPainter, msg: Message, rect: QRectF,
                    extra_h: float, is_right: bool):
        style = self._style(msg, None, is_right)
        self._draw_bubble_shape(p, rect, style.bubbleColor, is_right)
        # 语音图标 + 时长
        pad = style.padding * self.scale
        icon_color = style.fontColor or C.DEFAULT_COLORS["voice_icon"]
        dur = max(1, msg.voiceDuration)
        # 图标位置：左侧气泡图标在左，右侧镜像
        if is_right:
            self._draw_voice_icon(p,
                                  QPointF(rect.right() - pad - 14 * self.scale, rect.center().y()),
                                  icon_color, mirror=True)
            tx = rect.left() + pad
        else:
            self._draw_voice_icon(p,
                                  QPointF(rect.left() + pad + 14 * self.scale, rect.center().y()),
                                  icon_color, mirror=False)
            tx = rect.right() - pad - 40 * self.scale
        # 时长文字
        font = self.font(22)
        p.setFont(font)
        p.setPen(QColor(icon_color))
        p.drawText(QRectF(tx, rect.top(), 80 * self.scale, rect.height()),
                   Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if is_right else Qt.AlignmentFlag.AlignLeft),
                   f"{dur}\"")
        # 未读红点
        if msg.showUnreadDot:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(C.DEFAULT_COLORS["unread_dot"]))
            dot = 14 * self.scale
            cx = rect.right() + 18 * self.scale if is_right else rect.left() - 18 * self.scale - dot
            p.drawEllipse(QRectF(cx, rect.center().y() - dot / 2, dot, dot))
        # 转文字
        if msg.showVoiceText and msg.voiceText and extra_h > 0:
            font2 = self.font(22)
            p.setFont(font2)
            p.setPen(QColor(C.DEFAULT_COLORS["voice_font"]))
            wrap_rect = QRectF(rect.left() - 10 * self.scale, rect.bottom() + 8 * self.scale,
                               rect.width() + 60 * self.scale, extra_h)
            p.drawText(wrap_rect,
                       int(Qt.TextFlag.TextWrapAnywhere) | int(Qt.AlignmentFlag.AlignTop),
                       msg.voiceText)

    def _draw_image_message(self, p: QPainter, msg: Message, rect: QRectF):
        """绘制图片消息：圆角裁剪显示原图缩放。"""
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = C.MSG_IMAGE_RADIUS * self.scale
        # 圆角裁剪
        path_clip = QPainterPath()
        path_clip.addRoundedRect(rect, r, r)
        p.setClipPath(path_clip)
        pm = _load_pixmap(msg.imagePath) if msg.imagePath else None
        if pm and not pm.isNull():
            p.drawPixmap(rect, pm, QRectF(0, 0, pm.width(), pm.height()))
        else:
            # 占位：浅灰底 + 图片图标
            p.fillRect(rect, QColor("#E0E0E0"))
            icon_color = "#999999"
            pen = QPen_(icon_color, 3 * self.scale)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            cx, cy = rect.center().x(), rect.center().y()
            s = min(rect.width(), rect.height()) * 0.25
            p.drawRect(QRectF(cx - s, cy - s * 0.7, s * 2, s * 1.4))
            p.drawLine(QPointF(cx - s, cy + s * 0.2), QPointF(cx + s, cy - s * 0.5))
            # 顶部小圆（太阳）
            p.setBrush(QColor(icon_color))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QRectF(cx + s * 0.4, cy - s * 0.5, s * 0.3, s * 0.3))
        p.restore()
        # 边框
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen_("#D0D0D0", 1 * self.scale))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, r, r)
        p.restore()

    def _draw_transfer_message(self, p: QPainter, msg: Message,
                                 rect: QRectF, is_right: bool):
        """绘制微信风格转账卡片。"""
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # 微信转账橙色卡片
        bg_color = "#FE9C2E"  # 转账橙
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(bg_color))
        p.drawRoundedRect(rect, 10 * self.scale, 10 * self.scale)
        # 顶部小字"微信转账"
        title_font = self.font(C.TRANSFER_NOTE_FONT - 2)
        p.setFont(title_font)
        p.setPen(QColor("#FFFFFF"))
        pad = 14 * self.scale
        p.drawText(QRectF(rect.left() + pad, rect.top() + pad,
                          rect.width() - 2 * pad, 30 * self.scale),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   "微信转账")
        # 金额
        amt = msg.transferAmount or "0.00"
        amount_font = self.font(C.TRANSFER_AMOUNT_FONT, 700)
        p.setFont(amount_font)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(rect.left() + pad, rect.top() + 50 * self.scale,
                          rect.width() - 2 * pad, 60 * self.scale),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   f"￥{amt}")
        # 说明
        note = msg.transferNote or "转账给"
        if not msg.transferNote:
            # 默认收款方
            note = f"转账给 {msg.transferPayee}" if msg.transferPayee else "转账"
        note_font = self.font(C.TRANSFER_NOTE_FONT)
        p.setFont(note_font)
        p.setPen(QColor("#FFE0B0"))
        p.drawText(QRectF(rect.left() + pad, rect.bottom() - 38 * self.scale,
                          rect.width() - 2 * pad, 26 * self.scale),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   note)
        p.restore()

    def _draw_voice_icon(self, p: QPainter, center: QPointF, color: str, mirror: bool):
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen_(color, 2.5 * self.scale)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        r = 6 * self.scale
        x, y = center.x(), center.y()
        sign = -1 if mirror else 1
        # 喇叭三角
        p.setBrush(QColor(color))
        p.setPen(Qt.PenStyle.NoPen)
        poly = QPolygonF([
            QPointF(x + sign * (-r), y - r * 0.6),
            QPointF(x + sign * (-r), y + r * 0.6),
            QPointF(x, y),
        ])
        p.drawPolygon(poly)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        # 声波弧线（从喇叭口向外）
        for rr in (r * 0.7, r * 1.2, r * 1.7):
            if not mirror:
                arc_rect = QRectF(x, y - rr, rr * 2, rr * 2)
                p.drawArc(arc_rect, 50 * 16, 80 * 16)
            else:
                arc_rect = QRectF(x - rr * 2, y - rr, rr * 2, rr * 2)
                p.drawArc(arc_rect, -50 * 16 - 80 * 16, 80 * 16)
        p.restore()

    def _draw_selection(self, p: QPainter, rect: QRectF):
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen_(C.DEFAULT_COLORS["right_bubble"], 3 * self.scale, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect.adjusted(-4, -4, 4, 4), 8 * self.scale, 8 * self.scale)
        p.restore()


class MomentRenderer:
    """朋友圈渲染器"""

    def __init__(self, project: Project, moments: list[MomentPost],
                 width: int, height: int):
        self.project = project
        self.moments = moments
        self.w = width
        self.h = height
        self.scale = width / 1080.0
        self._layout: LayoutResult | None = None
        self.selected_id: str | None = None

    @property
    def margin_x(self) -> float:
        return 28 * self.scale

    def font(self, size: float, weight: int = 400) -> QFont:
        f = QFont(C.DEFAULT_FONT_FAMILY)
        f.setPixelSize(int(size * self.scale))
        f.setWeight(QFont.Weight(weight))
        return f

    def layout(self) -> LayoutResult:
        if self._layout is not None:
            return self._layout
        res = LayoutResult()
        y = self._cover_h() + 20 * self.scale
        mx = self.margin_x
        for m in self.moments:
            av = C.MOMENT_AVATAR_SIZE * self.scale
            pad = 8 * self.scale
            content_font = self.font(C.MOMENT_CONTENT_FONT)
            fm = QFontMetrics(content_font)
            max_w = self.w - 2 * mx - av - pad - 20 * self.scale
            lines = self._wrap(m.content, fm, max_w)
            text_h = fm.lineSpacing() * len(lines)
            # 配图高度：单张适度放大展示
            image_h = 0
            if m.images:
                img_size = C.MOMENT_IMAGE_SIZE * self.scale
                image_h = img_size + 12 * self.scale
            # 点赞 + 评论高度
            extra_h = 0
            likes_h = 0
            comments_h = 0
            if m.likes:
                likes_h = fm.lineSpacing() + 16 * self.scale
            if m.comments:
                comments_h = fm.lineSpacing() * len(m.comments) + 16 * self.scale
            extra_h = likes_h + comments_h
            # 时间 + 操作行
            meta_h = self.font(C.MOMENT_TIME_FONT).pixelSize() + 20 * self.scale
            total = max(av, text_h) + image_h + 12 * self.scale + extra_h + meta_h
            res.regions.append(HitRegion(m.id, QRectF(mx, y, self.w - 2 * mx, total), "moment"))
            y += total + 12 * self.scale
        res.content_height = y
        res.overflow = y > self.h
        self._layout = res
        return res

    def _cover_h(self) -> float:
        return 380 * self.scale

    def _wrap(self, text: str, fm: QFontMetrics, max_w: float) -> list[str]:
        lines = []
        for para in text.split("\n"):
            if para == "":
                lines.append("")
                continue
            cur = ""
            for ch in para:
                test = cur + ch
                if fm.horizontalAdvance(test) > max_w and cur:
                    lines.append(cur)
                    cur = ch
                else:
                    cur = test
            lines.append(cur)
        return lines or [""]

    def paint(self, p: QPainter):
        self._draw_cover(p)
        layout = self.layout()
        mx = self.margin_x
        for region in layout.regions:
            m = self._find(region.msg_id)
            if m is None:
                continue
            self._draw_post(p, m, region.rect)
            if region.msg_id == self.selected_id:
                p.save()
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                p.setPen(QPen_(C.DEFAULT_COLORS["right_bubble"], 3 * self.scale, Qt.PenStyle.DashLine))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(region.rect.adjusted(-4, -4, 4, 4), 8 * self.scale, 8 * self.scale)
                p.restore()

    def _find(self, mid: str) -> MomentPost | None:
        for m in self.moments:
            if m.id == mid:
                return m
        return None

    def _draw_cover(self, p: QPainter):
        # 顶部封面区
        cover_rect = QRectF(0, 0, self.w, self._cover_h())
        p.fillRect(cover_rect, QColor("#4A4A4A"))
        # 用户信息卡（右上角头像 + 昵称，覆盖在封面底部）
        av = C.MOMENT_AVATAR_SIZE * self.scale
        name = self._self_name()
        # 昵称
        font = self.font(C.MOMENT_CONTENT_FONT, 600)
        p.setFont(font)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(self.margin_x, self._cover_h() - av - 6 * self.scale,
                         self.w - 2 * self.margin_x - av - 12 * self.scale, av),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, name)
        # 头像
        ch = self.project.characters[0] if self.project.characters else None
        pm = _avatar_pixmap(ch, int(av))
        ax = self.w - self.margin_x - av
        ay = self._cover_h() - av + 6 * self.scale
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(C.DEFAULT_COLORS["moment_bg"]))
        p.drawRoundedRect(QRectF(ax, ay, av, av), 8 * self.scale, 8 * self.scale)
        if pm and not pm.isNull():
            p.drawPixmap(QRectF(ax, ay, av, av), pm, QRectF(0, 0, pm.width(), pm.height()))
        p.restore()
        # 封面下方背景
        p.fillRect(QRectF(0, self._cover_h(), self.w, self.h - self._cover_h()),
                   QColor(C.DEFAULT_COLORS["moment_bg"]))

    def _self_name(self) -> str:
        if self.project.characters:
            return self.project.characters[0].name
        return "我"

    def _draw_post(self, p: QPainter, m: MomentPost, rect: QRectF):
        av = C.MOMENT_AVATAR_SIZE * self.scale
        pad = 8 * self.scale
        # 头像
        author = self.project.get_character(m.authorId)
        pm = _avatar_pixmap(author, int(av))
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#DDDDDD"))
        p.drawRoundedRect(QRectF(rect.left(), rect.top(), av, av),
                          8 * self.scale, 8 * self.scale)
        if pm and not pm.isNull():
            p.drawPixmap(QRectF(rect.left(), rect.top(), av, av), pm,
                         QRectF(0, 0, pm.width(), pm.height()))
        p.restore()
        # 昵称
        nick = author.name if author else (m.authorName or "匿名")
        nick_font = self.font(30, 500)
        p.setFont(nick_font)
        p.setPen(QColor(C.DEFAULT_COLORS["moment_link"]))
        p.drawText(QRectF(rect.left() + av + pad, rect.top(),
                         self.w - 2 * self.margin_x - av - pad, av),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, nick)
        # 内容
        content_font = self.font(C.MOMENT_CONTENT_FONT)
        p.setFont(content_font)
        p.setPen(QColor(C.DEFAULT_COLORS["moment_font"]))
        fm = QFontMetrics(content_font)
        max_w = self.w - 2 * self.margin_x - av - pad - 20 * self.scale
        lines = self._wrap(m.content, fm, max_w)
        ty = rect.top() + av + 4 * self.scale
        for line in lines:
            p.drawText(QRectF(rect.left() + av + pad, ty, max_w, fm.lineSpacing()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, line)
            ty += fm.lineSpacing()
        # 配图（单张，适度放大展示）
        if m.images:
            img_size = C.MOMENT_IMAGE_SIZE * self.scale
            img_x = rect.left() + av + pad
            img_rect = QRectF(img_x, ty + 6 * self.scale, img_size, img_size)
            p.save()
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            r = 8 * self.scale
            path_clip = QPainterPath()
            path_clip.addRoundedRect(img_rect, r, r)
            p.setClipPath(path_clip)
            pm = _load_pixmap(m.images[0]) if m.images and m.images[0] else None
            if pm and not pm.isNull():
                # 居中裁剪为正方形再缩放
                cropped = _square_crop_and_scale(pm, int(img_size))
                p.drawPixmap(img_rect, cropped, QRectF(0, 0, cropped.width(), cropped.height()))
            else:
                p.fillRect(img_rect, QColor("#E0E0E0"))
            p.restore()
            # 边框
            p.save()
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen_("#D8D8D8", 1 * self.scale))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(img_rect, 8 * self.scale, 8 * self.scale)
            p.restore()
            ty = img_rect.bottom() + 12 * self.scale
        # 时间 + 操作
        meta_font = self.font(C.MOMENT_TIME_FONT)
        p.setFont(meta_font)
        p.setPen(QColor(C.DEFAULT_COLORS["moment_meta"]))
        p.drawText(QRectF(rect.left() + av + pad, ty + 6 * self.scale,
                         max_w, meta_font.pixelSize() + 6 * self.scale),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, m.timeText)
        ty += meta_font.pixelSize() + 18 * self.scale
        # 点赞/评论区块
        block_x = rect.left() + av + pad
        block_w = max_w
        block_y = ty
        has_block = bool(m.likes or m.comments)
        if has_block:
            p.save()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(C.DEFAULT_COLORS["moment_bg"]).darker(104))
            p.drawRoundedRect(QRectF(block_x, block_y, block_w,
                                     (1 if m.likes else 0) * (fm.lineSpacing() + 8 * self.scale) +
                                     len(m.comments) * (fm.lineSpacing() + 4 * self.scale) + 8 * self.scale),
                              6 * self.scale, 6 * self.scale)
            p.restore()
            by = block_y + 4 * self.scale
            if m.likes:
                like_font = self.font(26)
                p.setFont(like_font)
                p.setPen(QColor(C.DEFAULT_COLORS["moment_link"]))
                like_text = "❤ " + ", ".join(m.likes)
                p.drawText(QRectF(block_x + 10 * self.scale, by, block_w - 20 * self.scale,
                                  fm.lineSpacing()),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, like_text)
                by += fm.lineSpacing() + 8 * self.scale
                if m.comments:
                    p.setPen(QColor(C.DEFAULT_COLORS["moment_meta"]).darker(110))
                    p.drawLine(QPointF(block_x + 10 * self.scale, by),
                               QPointF(block_x + block_w - 10 * self.scale, by))
                    by += 6 * self.scale
            cfont = self.font(26)
            p.setFont(cfont)
            for c in m.comments:
                txt = f"{c.nickname}：{c.content}"
                p.setPen(QColor(C.DEFAULT_COLORS["moment_link"]))
                # 先画昵称蓝色
                nick_w = QFontMetrics(cfont).horizontalAdvance(c.nickname + "：")
                p.drawText(QRectF(block_x + 10 * self.scale, by, nick_w, fm.lineSpacing()),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                           c.nickname + "：")
                p.setPen(QColor(C.DEFAULT_COLORS["moment_font"]))
                p.drawText(QRectF(block_x + 10 * self.scale + nick_w, by,
                                 block_w - 20 * self.scale - nick_w, fm.lineSpacing()),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, c.content)
                by += fm.lineSpacing() + 4 * self.scale


def QPen_(color, width: float, style=Qt.PenStyle.SolidLine):
    from PySide6.QtGui import QPen
    pen = QPen(QColor(color) if isinstance(color, str) else color, width)
    pen.setStyle(style)
    return pen
