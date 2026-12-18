# -*- coding: utf-8 -*-
"""右侧属性面板：根据选中对象动态变化。

- 未选中：画布与会话属性（分辨率、背景、气泡颜色、字体样式）
- 选中消息：消息类型、发送方、内容、气泡/字体颜色、语音属性
- 选中朋友圈：发布者、内容、点赞、评论（直接跳转编辑对话框）
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QGroupBox, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QDoubleSpinBox,
    QVBoxLayout, QWidget)

from .. import constants as C
from ..models import Conversation, Message, MomentPost, Project
from ..renderer import clear_image_cache
from .dialogs import ColorButton
from . import dialogs


class PropertyPanel(QWidget):
    changed = Signal()       # 属性变更，需刷新画布
    edit_moment = Signal(str)  # 请求打开朋友圈编辑

    def __init__(self, project: Project, palette: dict, parent=None):
        super().__init__(parent)
        self.project = project
        self.palette_ref = palette
        self._conv: Conversation | None = None
        self._msg: Message | None = None
        self._moment: MomentPost | None = None
        self._block = False
        self._build()

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.container = QWidget()
        self.layout_v = QVBoxLayout(self.container)
        self.layout_v.setContentsMargins(8, 8, 8, 8)
        self.layout_v.setSpacing(8)
        self.scroll.setWidget(self.container)
        outer.addWidget(self.scroll)

        self._empty_label = QLabel("选择会话或消息以编辑属性")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._canvas_group = QGroupBox("画布与会话")
        self._build_canvas_group()
        self._msg_group = QGroupBox("消息属性")
        self._build_msg_group()
        self._moment_group = QGroupBox("朋友圈")
        self._build_moment_group()

        for w in (self._canvas_group, self._msg_group, self._moment_group):
            self.layout_v.addWidget(w)
        self.layout_v.addStretch()
        self._show_only(self._empty_label)

    def _show_only(self, target):
        for w in (self._empty_label, self._canvas_group, self._msg_group, self._moment_group):
            w.setVisible(w is target)

    # ---- 画布/会话属性 ----
    def _build_canvas_group(self):
        f = QFormLayout(self._canvas_group)
        self.res_combo = QComboBox()
        for k in C.RESOLUTIONS:
            self.res_combo.addItem(k)
        self.res_combo.currentIndexChanged.connect(self._on_resolution)
        f.addRow("分辨率：", self.res_combo)

        # 背景快捷
        self.bg_color = ColorButton(C.DEFAULT_COLORS["chat_bg"])
        self.bg_color.colorChanged.connect(self._on_canvas_bg_color)
        f.addRow("背景颜色：", self.bg_color)
        self.bg_btn = QPushButton("更换背景图")
        self.bg_btn.clicked.connect(self._pick_bg)
        f.addRow("", self.bg_btn)
        self.bg_brightness = QSpinBox()
        self.bg_brightness.setRange(0, 100)
        self.bg_brightness.valueChanged.connect(self._on_canvas_bg_brightness)
        f.addRow("背景亮度：", self.bg_brightness)

        # 气泡颜色
        self.left_bubble = ColorButton(C.DEFAULT_COLORS["left_bubble"])
        self.left_font = ColorButton(C.DEFAULT_COLORS["left_font"])
        self.right_bubble = ColorButton(C.DEFAULT_COLORS["right_bubble"])
        self.right_font = ColorButton(C.DEFAULT_COLORS["right_font"])
        self.left_bubble.colorChanged.connect(self._on_canvas_colors)
        self.left_font.colorChanged.connect(self._on_canvas_colors)
        self.right_bubble.colorChanged.connect(self._on_canvas_colors)
        self.right_font.colorChanged.connect(self._on_canvas_colors)
        f.addRow("左侧气泡：", self.left_bubble)
        f.addRow("左侧字体：", self.left_font)
        f.addRow("右侧气泡：", self.right_bubble)
        f.addRow("右侧字体：", self.right_font)

    def _pick_bg(self):
        if self._conv is None:
            return
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        path, _ = QFileDialog.getOpenFileName(self, "选择背景图",
            "", "图片 (*.png *.jpg *.jpeg *.webp)")
        if not path:
            return
        if __import__("os").path.getsize(path) / (1024 * 1024) > C.MAX_BG_MB:
            QMessageBox.warning(self, "图片过大", f"背景图不能超过 {C.MAX_BG_MB}MB。")
            return
        new_path = dialogs._import_image(path, "bg")
        if new_path:
            self._conv.background.imagePath = new_path
            self._conv.background.type = C.BG_IMAGE
            clear_image_cache()
            self.changed.emit()

    def _on_resolution(self):
        if self._block:
            return
        key = self.res_combo.currentText()
        self.project.settings.resolution = key
        self.changed.emit()

    def _on_canvas_bg_color(self, color: str):
        if self._block or self._conv is None:
            return
        self._conv.background.color = color
        self.changed.emit()

    def _on_canvas_bg_brightness(self, val: int):
        if self._block or self._conv is None:
            return
        self._conv.background.brightness = val
        clear_image_cache()
        self.changed.emit()

    def _on_canvas_colors(self):
        if self._block or self._conv is None:
            return
        self._conv.leftBubbleColor = self.left_bubble.color
        self._conv.leftFontColor = self.left_font.color
        self._conv.rightBubbleColor = self.right_bubble.color
        self._conv.rightFontColor = self.right_font.color
        self.changed.emit()

    # ---- 消息属性 ----
    def _build_msg_group(self):
        f = QFormLayout(self._msg_group)
        self.m_type = QComboBox()
        self.m_type.addItem("文本", C.MSG_TEXT)
        self.m_type.addItem("语音", C.MSG_VOICE)
        self.m_type.addItem("图片", C.MSG_IMAGE)
        self.m_type.addItem("转账", C.MSG_TRANSFER)
        self.m_type.addItem("时间戳", C.MSG_TIMESTAMP)
        self.m_type.addItem("系统提示", C.MSG_SYSTEM)
        self.m_type.currentIndexChanged.connect(self._on_type)
        f.addRow("类型：", self.m_type)

        self.m_sender = QComboBox()
        self.m_sender.currentIndexChanged.connect(self._on_sender)
        f.addRow("发送者：", self.m_sender)

        self.m_side = QComboBox()
        self.m_side.addItem("左侧（对方）", "left")
        self.m_side.addItem("右侧（我）", "right")
        self.m_side.currentIndexChanged.connect(self._on_side)
        f.addRow("方向：", self.m_side)

        self.m_content = QPlainTextEdit()
        self.m_content.setFixedHeight(90)
        self.m_content.textChanged.connect(self._on_content)
        f.addRow("内容：", self.m_content)

        # 语音属性
        self.voice_box = QGroupBox("语音属性")
        vf = QFormLayout(self.voice_box)
        self.m_duration = QSpinBox()
        self.m_duration.setRange(1, 60)
        self.m_duration.valueChanged.connect(self._on_voice)
        vf.addRow("时长(秒)：", self.m_duration)
        self.m_show_text = QCheckBox("显示转文字")
        self.m_show_text.toggled.connect(self._on_voice)
        vf.addRow("", self.m_show_text)
        self.m_voice_text = QLineEdit()
        self.m_voice_text.textChanged.connect(self._on_voice)
        vf.addRow("识别文本：", self.m_voice_text)
        self.m_unread = QCheckBox("显示未读红点")
        self.m_unread.toggled.connect(self._on_voice)
        vf.addRow("", self.m_unread)
        f.addRow(self.voice_box)

        # 图片属性
        self.image_box = QGroupBox("图片属性")
        imf = QFormLayout(self.image_box)
        self.m_image_btn = QPushButton("选择图片…")
        self.m_image_btn.clicked.connect(self._pick_msg_image)
        imf.addRow(self.m_image_btn)
        self.m_image_path = QLineEdit()
        self.m_image_path.setReadOnly(True)
        self.m_image_path.textChanged.connect(self._on_image_path)
        imf.addRow("路径：", self.m_image_path)
        f.addRow(self.image_box)

        # 转账属性
        self.transfer_box = QGroupBox("转账属性")
        trf = QFormLayout(self.transfer_box)
        self.m_transfer_amount = QLineEdit()
        self.m_transfer_amount.setPlaceholderText("如 0.01")
        self.m_transfer_amount.textChanged.connect(self._on_transfer)
        trf.addRow("金额(元)：", self.m_transfer_amount)
        self.m_transfer_note = QLineEdit()
        self.m_transfer_note.setPlaceholderText("转账说明，如 转账给")
        self.m_transfer_note.textChanged.connect(self._on_transfer)
        trf.addRow("说明：", self.m_transfer_note)
        self.m_transfer_payee = QLineEdit()
        self.m_transfer_payee.setPlaceholderText("收款人昵称（可选）")
        self.m_transfer_payee.textChanged.connect(self._on_transfer)
        trf.addRow("收款人：", self.m_transfer_payee)
        f.addRow(self.transfer_box)

        # 气泡样式
        self.m_bubble = ColorButton(C.DEFAULT_COLORS["left_bubble"])
        self.m_font = ColorButton(C.DEFAULT_COLORS["left_font"])
        self.m_bubble.colorChanged.connect(lambda _c: self._on_style())
        self.m_font.colorChanged.connect(lambda _c: self._on_style())
        f.addRow("气泡颜色：", self.m_bubble)
        f.addRow("字体颜色：", self.m_font)
        self.m_font_size = QSpinBox()
        self.m_font_size.setRange(16, 80)
        self.m_font_size.valueChanged.connect(self._on_style)
        f.addRow("字号：", self.m_font_size)
        self.m_radius = QSpinBox()
        self.m_radius.setRange(0, 40)
        self.m_radius.valueChanged.connect(self._on_style)
        f.addRow("圆角：", self.m_radius)
        self.m_padding = QSpinBox()
        self.m_padding.setRange(4, 60)
        self.m_padding.valueChanged.connect(self._on_style)
        f.addRow("内边距：", self.m_padding)
        self.m_weight = QComboBox()
        self.m_weight.addItem("常规", 400)
        self.m_weight.addItem("中等", 500)
        self.m_weight.addItem("加粗", 700)
        self.m_weight.currentIndexChanged.connect(self._on_style)
        f.addRow("字重：", self.m_weight)

        # 群聊显示
        self.show_nick = QCheckBox("显示昵称")
        self.show_nick.toggled.connect(self._on_group_show)
        self.show_av = QCheckBox("显示头像")
        self.show_av.toggled.connect(self._on_group_show)
        f.addRow("群聊显示：", self._group_show_widget([self.show_nick, self.show_av]))

    def _group_show_widget(self, widgets):
        w = QWidget()
        h = QVBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        for x in widgets:
            h.addWidget(x)
        return w

    # ---- 朋友圈属性 ----
    def _build_moment_group(self):
        v = QVBoxLayout(self._moment_group)
        self.moment_label = QLabel()
        self.moment_label.setWordWrap(True)
        v.addWidget(self.moment_label)
        self.btn_edit_moment = QPushButton("编辑朋友圈…")
        self.btn_edit_moment.clicked.connect(self._edit_current_moment)
        v.addWidget(self.btn_edit_moment)

    def _edit_current_moment(self):
        if self._moment:
            self.edit_moment.emit(self._moment.id)

    # ---- 公共：设置选中对象 ----
    def set_canvas_context(self, conv: Conversation | None):
        self._conv = conv
        self._msg = None
        self._moment = None
        self._block = True
        self.res_combo.setCurrentText(self.project.settings.resolution)
        if conv:
            self.bg_color.setColor(conv.background.color or C.DEFAULT_COLORS["chat_bg"])
            self.bg_brightness.setValue(conv.background.brightness)
            self.left_bubble.setColor(conv.leftBubbleColor)
            self.right_bubble.setColor(conv.rightBubbleColor)
            self.left_font.setColor(conv.leftFontColor)
            self.right_font.setColor(conv.rightFontColor)
            self._show_only(self._canvas_group)
        else:
            self._show_only(self._empty_label)
        self._block = False

    def set_message(self, msg: Message | None, conv: Conversation | None):
        self._conv = conv
        self._msg = msg
        self._moment = None
        self._block = True
        if msg is None or conv is None:
            self.set_canvas_context(conv)
            return
        self._show_only(self._msg_group)
        # 类型
        for i in range(self.m_type.count()):
            if self.m_type.itemData(i) == msg.type:
                self.m_type.setCurrentIndex(i)
                break
        # 发送者列表
        self.m_sender.blockSignals(True)
        self.m_sender.clear()
        if conv.type == C.CHAT_GROUP:
            for cid in conv.participantIds:
                ch = self.project.get_character(cid)
                if ch:
                    self.m_sender.addItem(ch.name, cid)
            if conv.rightId:
                ch = self.project.get_character(conv.rightId)
                if ch and conv.rightId not in conv.participantIds:
                    self.m_sender.addItem(ch.name, conv.rightId)
        else:
            if conv.leftId:
                ch = self.project.get_character(conv.leftId)
                self.m_sender.addItem("对方：" + ch.name if ch else "对方", conv.leftId)
            if conv.rightId:
                ch = self.project.get_character(conv.rightId)
                self.m_sender.addItem("我：" + ch.name if ch else "我", conv.rightId)
        for i in range(self.m_sender.count()):
            if self.m_sender.itemData(i) == msg.senderId:
                self.m_sender.setCurrentIndex(i)
                break
        self.m_sender.blockSignals(False)
        # 方向
        for i in range(self.m_side.count()):
            if self.m_side.itemData(i) == msg.side:
                self.m_side.setCurrentIndex(i)
                break
        self.m_content.setPlainText(msg.content)
        self.m_duration.setValue(msg.voiceDuration or 1)
        self.m_show_text.setChecked(msg.showVoiceText)
        self.m_voice_text.setText(msg.voiceText)
        self.m_unread.setChecked(msg.showUnreadDot)
        # 图片 / 转账字段
        self.m_image_path.blockSignals(True)
        self.m_image_path.setText(msg.imagePath)
        self.m_image_path.blockSignals(False)
        self.m_transfer_amount.blockSignals(True)
        self.m_transfer_amount.setText(msg.transferAmount)
        self.m_transfer_amount.blockSignals(False)
        self.m_transfer_note.blockSignals(True)
        self.m_transfer_note.setText(msg.transferNote)
        self.m_transfer_note.blockSignals(False)
        self.m_transfer_payee.blockSignals(True)
        self.m_transfer_payee.setText(msg.transferPayee)
        self.m_transfer_payee.blockSignals(False)
        self.m_bubble.setColor(msg.bubbleStyle.bubbleColor or conv.leftBubbleColor)
        self.m_font.setColor(msg.bubbleStyle.fontColor or conv.leftFontColor)
        self.m_font_size.setValue(msg.bubbleStyle.fontSize or C.DEFAULT_FONT_SIZE)
        self.m_radius.setValue(msg.bubbleStyle.borderRadius or C.DEFAULT_BUBBLE_RADIUS)
        self.m_padding.setValue(msg.bubbleStyle.padding or C.DEFAULT_BUBBLE_PADDING)
        for i in range(self.m_weight.count()):
            if self.m_weight.itemData(i) == (msg.bubbleStyle.fontWeight or C.DEFAULT_FONT_WEIGHT):
                self.m_weight.setCurrentIndex(i)
                break
        self.show_nick.setChecked(msg.showNickname)
        self.show_av.setChecked(msg.showAvatar)
        self._update_voice_visibility()
        self._block = False

    def set_moment(self, moment: MomentPost | None):
        self._moment = moment
        self._msg = None
        self._conv = None
        if moment is None:
            self._show_only(self._empty_label)
            return
        self._show_only(self._moment_group)
        ch = self.project.get_character(moment.authorId)
        name = ch.name if ch else (moment.authorName or "匿名")
        self.moment_label.setText(
            f"<b>发布者：</b>{name}<br><b>时间：</b>{moment.timeText}<br>"
            f"<b>点赞：</b>{', '.join(moment.likes) or '无'}<br>"
            f"<b>评论：</b>{len(moment.comments)} 条")

    # ---- 事件处理 ----
    def _on_type(self):
        if self._block or self._msg is None:
            return
        t = self.m_type.currentData()
        self._msg.type = t
        if t == C.MSG_VOICE and not self._msg.voiceDuration:
            self._msg.voiceDuration = 5
        self._update_voice_visibility()
        self.changed.emit()

    def _on_sender(self):
        if self._block or self._msg is None:
            return
        cid = self.m_sender.currentData()
        self._msg.senderId = cid or ""
        # 群聊中根据是否为"我"决定 side
        if self._conv and self._conv.type == C.CHAT_GROUP:
            is_me = (cid == self._conv.rightId)
            self._msg.side = "right" if is_me else "left"
            self.m_side.blockSignals(True)
            for i in range(self.m_side.count()):
                if self.m_side.itemData(i) == self._msg.side:
                    self.m_side.setCurrentIndex(i)
            self.m_side.blockSignals(False)
        self.changed.emit()

    def _on_side(self):
        if self._block or self._msg is None or self._conv is None:
            return
        self._msg.side = self.m_side.currentData()
        # 单聊中切换 side 同时切换 senderId
        if self._conv.type == C.CHAT_SINGLE:
            if self._msg.side == "left":
                self._msg.senderId = self._conv.leftId
            else:
                self._msg.senderId = self._conv.rightId
        self.changed.emit()

    def _on_content(self):
        if self._block or self._msg is None:
            return
        self._msg.content = self.m_content.toPlainText()
        self.changed.emit()

    def _on_voice(self):
        if self._block or self._msg is None:
            return
        self._msg.voiceDuration = self.m_duration.value()
        self._msg.showVoiceText = self.m_show_text.isChecked()
        self._msg.voiceText = self.m_voice_text.text()
        self._msg.showUnreadDot = self.m_unread.isChecked()
        self.changed.emit()

    def _pick_msg_image(self):
        if self._block or self._msg is None:
            return
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        path, _ = QFileDialog.getOpenFileName(self, "选择图片",
            "", "图片 (*.png *.jpg *.jpeg *.webp)")
        if not path:
            return
        import os
        if os.path.getsize(path) / (1024 * 1024) > C.MAX_AVATAR_MB:
            QMessageBox.warning(self, "图片过大", f"图片不能超过 {C.MAX_AVATAR_MB}MB。")
            return
        new_path = dialogs._import_image(path, "msgimg")
        if new_path:
            self.m_image_path.blockSignals(True)
            self.m_image_path.setText(new_path)
            self.m_image_path.blockSignals(False)
            self._msg.imagePath = new_path
            clear_image_cache()
            self.changed.emit()

    def _on_image_path(self):
        if self._block or self._msg is None:
            return
        self._msg.imagePath = self.m_image_path.text()
        clear_image_cache()
        self.changed.emit()

    def _on_transfer(self):
        if self._block or self._msg is None:
            return
        self._msg.transferAmount = self.m_transfer_amount.text().strip()
        self._msg.transferNote = self.m_transfer_note.text().strip()
        self._msg.transferPayee = self.m_transfer_payee.text().strip()
        self.changed.emit()

    def _on_style(self):
        if self._block or self._msg is None:
            return
        self._msg.bubbleStyle.bubbleColor = self.m_bubble.color
        self._msg.bubbleStyle.fontColor = self.m_font.color
        self._msg.bubbleStyle.fontSize = self.m_font_size.value()
        self._msg.bubbleStyle.borderRadius = self.m_radius.value()
        self._msg.bubbleStyle.padding = self.m_padding.value()
        self._msg.bubbleStyle.fontWeight = self.m_weight.currentData()
        self.changed.emit()

    def _on_group_show(self):
        if self._block or self._msg is None:
            return
        self._msg.showNickname = self.show_nick.isChecked()
        self._msg.showAvatar = self.show_av.isChecked()
        self.changed.emit()

    def _update_voice_visibility(self):
        if self._msg:
            t = self.m_type.currentData() or self._msg.type
        else:
            t = None
        is_voice = (t == C.MSG_VOICE)
        is_image = (t == C.MSG_IMAGE)
        is_transfer = (t == C.MSG_TRANSFER)
        not_meta = self._msg is not None and self._msg.type not in (C.MSG_TIMESTAMP, C.MSG_SYSTEM)
        self.voice_box.setVisible(is_voice)
        self.image_box.setVisible(is_image)
        self.transfer_box.setVisible(is_transfer)
        # 气泡/字体样式对图片和转账不适用
        show_bubble = not_meta and not is_image and not is_transfer
        self.m_bubble.setVisible(show_bubble)
        self.m_font.setVisible(show_bubble)
        # 隐藏 meta 类型不需要的控件
        is_meta = self._msg is not None and self._msg.type in (C.MSG_TIMESTAMP, C.MSG_SYSTEM)
        for w in (self.m_sender, self.m_side, self.m_font_size, self.m_radius,
                  self.m_padding, self.m_weight, self.show_nick, self.show_av):
            if isinstance(w, QWidget):
                w.setVisible(not is_meta)
        # 图片消息无需"内容"文本框
        self.m_content.setVisible(not_meta and not is_image)

    def set_palette(self, palette: dict):
        self.palette_ref = palette
