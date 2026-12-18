# -*- coding: utf-8 -*-
"""编辑对话框：角色 / 会话 / 朋友圈。

每个对话框编辑对应模型对象，确定后写回模型数据（不直接触发撤销，由调用方记录）。
图片上传做尺寸/格式校验，头像自动方形裁剪并复制到应用数据目录。
"""
from __future__ import annotations

import os
import shutil

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog,
    QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
    QPushButton, QRadioButton, QScrollArea, QSpinBox, QSplitter,
    QStackedWidget, QVBoxLayout, QWidget)

from .. import constants as C
from ..icons import make_icon
from ..models import (
    Background, BubbleStyle, Character, Comment, Conversation, MomentPost,
    Message, Project)
from ..models import new_id
from ..renderer import _avatar_pixmap, clear_image_cache


def _app_data_dir() -> str:
    base = os.path.join(os.path.expanduser("~"), "Documents", "聊天截图模拟器")
    img_dir = os.path.join(base, "images")
    os.makedirs(img_dir, exist_ok=True)
    return img_dir


def _import_image(src: str, prefix: str = "img") -> str | None:
    """复制图片到应用目录并返回新路径；校验大小。"""
    if not src or not os.path.exists(src):
        return None
    size_mb = os.path.getsize(src) / (1024 * 1024)
    if size_mb > C.MAX_BG_MB:
        return None
    import uuid
    ext = os.path.splitext(src)[1].lower() or ".png"
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        return None
    dst = os.path.join(_app_data_dir(), f"{prefix}_{uuid.uuid4().hex[:8]}{ext}")
    shutil.copyfile(src, dst)
    return dst


class ColorButton(QPushButton):
    """颜色选择按钮：显示当前颜色，点击弹出 QColorDialog；颜色变化发信号。"""
    from PySide6.QtCore import Signal
    colorChanged = Signal(str)

    def __init__(self, color: str, parent=None):
        super().__init__(parent)
        self.color = color
        self.setFixedHeight(28)
        self.setMinimumWidth(90)
        self.setText(color.upper())
        self.clicked.connect(self._pick)

    def setColor(self, color: str):
        self.color = color
        self.setText(self.color.upper())
        self.update()

    def _pick(self):
        from PySide6.QtGui import QColor
        c = QColorDialog.getColor(QColor(self.color), self, "选择颜色")
        if c.isValid() and c.name() != self.color:
            self.color = c.name()
            self.setText(self.color.upper())
            self.update()
            self.colorChanged.emit(self.color)

    def paintEvent(self, _e):
        from PySide6.QtGui import QColor, QPainter
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(self.palette().buttonText().color())
        p.setBrush(QColor(self.color))
        p.drawRoundedRect(self.rect().adjusted(2, 2, -2, -2), 4, 4)
        p.setPen(self.palette().buttonText().color())
        p.drawText(self.rect(), 0x84, self.color.upper())


class CharacterDialog(QDialog):
    def __init__(self, project: Project, character: Character, palette: dict, parent=None):
        super().__init__(parent)
        self.project = project
        self.ch = character
        self.palette_ref = palette
        self._new_avatar_path = character.avatar
        self.setWindowTitle("角色编辑")
        self.setMinimumWidth(420)
        self._build()

    def _build(self):
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(self.ch.name)
        self.name.setMaxLength(C.MAX_NICKNAME_LEN)
        form.addRow("昵称：", self.name)

        av_row = QHBoxLayout()
        self.avatar_preview = QLabel()
        self.avatar_preview.setFixedSize(80, 80)
        self._update_avatar_preview()
        self.btn_avatar = QPushButton("选择头像")
        self.btn_avatar.clicked.connect(self._pick_avatar)
        self.btn_clear = QPushButton("使用默认")
        self.btn_clear.clicked.connect(self._clear_avatar)
        av_row.addWidget(self.avatar_preview)
        av_row.addWidget(self.btn_avatar)
        av_row.addWidget(self.btn_clear)
        av_row.addStretch()
        form.addRow("头像：", av_row)

        self.bubble = ColorButton(self.ch.defaultBubbleColor or C.DEFAULT_COLORS["left_bubble"])
        self.font = ColorButton(self.ch.defaultFontColor or C.DEFAULT_COLORS["left_font"])
        form.addRow("默认气泡颜色：", self.bubble)
        form.addRow("默认字体颜色：", self.font)
        v.addLayout(form)

        tip = QLabel("未上传头像时，系统自动生成“昵称首字 + 随机底色”。")
        tip.setStyleSheet(f"color: {self.palette_ref['placeholder']};")
        tip.setWordWrap(True)
        v.addWidget(tip)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _update_avatar_preview(self):
        from PySide6.QtGui import QIcon
        pm = _avatar_pixmap(self.ch if self._new_avatar_path else None, 80)
        # 临时用 self.ch 但替换 avatar
        old = self.ch.avatar
        self.ch.avatar = self._new_avatar_path
        pm = _avatar_pixmap(self.ch, 80)
        self.ch.avatar = old
        self.avatar_preview.setPixmap(pm)

    def _pick_avatar(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择头像",
            "", "图片 (*.png *.jpg *.jpeg *.webp)")
        if not path:
            return
        if os.path.getsize(path) / (1024 * 1024) > C.MAX_AVATAR_MB:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "头像过大", f"头像不能超过 {C.MAX_AVATAR_MB}MB。")
            return
        new_path = _import_image(path, "avatar")
        if new_path:
            self._new_avatar_path = new_path
            self._update_avatar_preview()

    def _clear_avatar(self):
        self._new_avatar_path = ""
        self._update_avatar_preview()

    def accept(self):
        self.ch.name = self.name.text().strip() or "未命名"
        self.ch.avatar = self._new_avatar_path
        self.ch.defaultBubbleColor = self.bubble.color
        self.ch.defaultFontColor = self.font.color
        super().accept()


class ConversationDialog(QDialog):
    def __init__(self, project: Project, conv: Conversation, palette: dict, parent=None):
        super().__init__(parent)
        self.project = project
        self.conv = conv
        self.palette_ref = palette
        self.setWindowTitle("会话属性")
        self.setMinimumWidth(480)
        self._build()

    def _build(self):
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.title = QLineEdit(self.conv.title)
        form.addRow("会话/群名称：", self.title)
        self.type_single = QRadioButton("单聊")
        self.type_group = QRadioButton("群聊")
        self.type_single.setChecked(self.conv.type == C.CHAT_SINGLE)
        self.type_group.setChecked(self.conv.type == C.CHAT_GROUP)
        tg = QHBoxLayout()
        tg.addWidget(self.type_single)
        tg.addWidget(self.type_group)
        tg.addStretch()
        self.type_single.toggled.connect(self._on_type_change)
        form.addRow("类型：", tg)
        v.addLayout(form)

        # 单聊角色选择
        self.single_box = QGroupBox("单聊角色")
        sf = QFormLayout(self.single_box)
        self.left_combo = QComboBox()
        self.right_combo = QComboBox()
        sf.addRow("左侧（对方）：", self.left_combo)
        sf.addRow("右侧（我）：", self.right_combo)
        v.addWidget(self.single_box)

        # 群聊成员
        self.group_box = QGroupBox("群聊成员")
        gv = QVBoxLayout(self.group_box)
        self.member_combo = QComboBox()
        self.btn_add_member = QPushButton("添加成员")
        self.btn_add_member.clicked.connect(self._add_member)
        gv.addWidget(QLabel("从角色库选择添加："))
        gm = QHBoxLayout()
        gm.addWidget(self.member_combo)
        gm.addWidget(self.btn_add_member)
        gm.addStretch()
        gv.addLayout(gm)
        self.member_list = QListWidget()
        gv.addWidget(self.member_list)
        self.btn_remove_member = QPushButton("移除选中")
        self.btn_remove_member.clicked.connect(self._remove_member)
        gv.addWidget(self.btn_remove_member)
        self.right_combo_member = QComboBox()
        gv.addWidget(QLabel("我的身份（显示在右侧）："))
        gv.addWidget(self.right_combo_member)
        mc = QHBoxLayout()
        mc.addWidget(QLabel("群人数显示："))
        self.member_count = QSpinBox()
        self.member_count.setRange(0, 9999)
        self.member_count.setValue(self.conv.groupMemberCount)
        self.member_count.setSpecialValueText("自动")
        mc.addWidget(self.member_count)
        mc.addStretch()
        gv.addLayout(mc)
        v.addWidget(self.group_box)
        self._on_type_change()

        # 背景设置
        bg_box = QGroupBox("聊天背景")
        bgl = QVBoxLayout(bg_box)
        self.bg_solid = QRadioButton("纯色")
        self.bg_image = QRadioButton("图片")
        self.bg_solid.setChecked(self.conv.background.type == C.BG_SOLID)
        self.bg_image.setChecked(self.conv.background.type == C.BG_IMAGE)
        bgr = QHBoxLayout()
        bgr.addWidget(self.bg_solid)
        bgr.addWidget(self.bg_image)
        bgr.addStretch()
        bgl.addLayout(bgr)
        self.bg_color = ColorButton(self.conv.background.color or C.DEFAULT_COLORS["chat_bg"])
        bgl.addWidget(QLabel("背景颜色："))
        bgl.addWidget(self.bg_color)
        self.bg_btn = QPushButton("选择背景图片")
        self.bg_btn.clicked.connect(self._pick_bg)
        self.bg_path_label = QLabel(self.conv.background.imagePath or "（无）")
        self.bg_path_label.setWordWrap(True)
        bgl.addWidget(self.bg_btn)
        bgl.addWidget(self.bg_path_label)
        self.bg_mode = QComboBox()
        self.bg_mode.addItems(["拉伸填充", "平铺", "居中", "模糊"])
        mode_map = {C.BG_STRETCH: 0, C.BG_TILE: 1, C.BG_CENTER: 2, C.BG_BLUR: 3}
        self.bg_mode.setCurrentIndex(mode_map.get(self.conv.background.displayMode, 0))
        bgl.addWidget(QLabel("显示方式："))
        bgl.addWidget(self.bg_mode)
        br = QHBoxLayout()
        br.addWidget(QLabel("亮度："))
        self.bg_brightness = QSpinBox()
        self.bg_brightness.setRange(0, 100)
        self.bg_brightness.setValue(self.conv.background.brightness)
        br.addWidget(self.bg_brightness)
        br.addStretch()
        bgl.addLayout(br)
        v.addWidget(bg_box)

        # 气泡颜色
        bub = QGroupBox("左右气泡颜色")
        bf = QFormLayout(bub)
        self.left_bubble = ColorButton(self.conv.leftBubbleColor)
        self.left_font = ColorButton(self.conv.leftFontColor)
        self.right_bubble = ColorButton(self.conv.rightBubbleColor)
        self.right_font = ColorButton(self.conv.rightFontColor)
        bf.addRow("左侧气泡：", self.left_bubble)
        bf.addRow("左侧字体：", self.left_font)
        bf.addRow("右侧气泡：", self.right_bubble)
        bf.addRow("右侧字体：", self.right_font)
        v.addWidget(bub)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

        self._refresh_combos()

    def _on_type_change(self):
        is_group = self.type_group.isChecked()
        self.single_box.setVisible(not is_group)
        self.group_box.setVisible(is_group)

    def _refresh_combos(self):
        for combo in (self.left_combo, self.right_combo, self.member_combo,
                      self.right_combo_member):
            combo.clear()
            combo.addItem("（无）", "")
            for ch in self.project.characters:
                combo.addItem(ch.name, ch.id)
        # 回显
        if self.conv.leftId:
            self.left_combo.setCurrentIndex(self._find_combo(self.left_combo, self.conv.leftId))
        if self.conv.rightId:
            self.right_combo.setCurrentIndex(self._find_combo(self.right_combo, self.conv.rightId))
        self.member_list.clear()
        for cid in self.conv.participantIds:
            ch = self.project.get_character(cid)
            it = QListWidgetItem(ch.name if ch else "（未知角色）")
            it.setData(0x100, cid)
            self.member_list.addItem(it)
        if self.conv.rightId:
            self.right_combo_member.setCurrentIndex(self._find_combo(self.right_combo_member, self.conv.rightId))

    def _find_combo(self, combo: QComboBox, cid: str) -> int:
        for i in range(combo.count()):
            if combo.itemData(i) == cid:
                return i
        return 0

    def _add_member(self):
        cid = self.member_combo.currentData()
        if cid and cid not in self.conv.participantIds:
            self.conv.participantIds.append(cid)
            self._refresh_combos()

    def _remove_member(self):
        items = self.member_list.selectedItems()
        for it in items:
            cid = it.data(0x100)
            if cid in self.conv.participantIds:
                self.conv.participantIds.remove(cid)
        self._refresh_combos()

    def _pick_bg(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择背景图",
            "", "图片 (*.png *.jpg *.jpeg *.webp)")
        if not path:
            return
        if os.path.getsize(path) / (1024 * 1024) > C.MAX_BG_MB:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "图片过大", f"背景图不能超过 {C.MAX_BG_MB}MB。")
            return
        new_path = _import_image(path, "bg")
        if new_path:
            self._pending_bg = new_path
            self.bg_path_label.setText(new_path)

    def accept(self):
        self.conv.title = self.title.text().strip() or "未命名"
        self.conv.type = C.CHAT_GROUP if self.type_group.isChecked() else C.CHAT_SINGLE
        if self.conv.type == C.CHAT_SINGLE:
            self.conv.leftId = self.left_combo.currentData() or ""
            self.conv.rightId = self.right_combo.currentData() or ""
        else:
            self.conv.rightId = self.right_combo_member.currentData() or ""
            self.conv.groupMemberCount = self.member_count.value()
        bg = self.conv.background
        bg.type = C.BG_IMAGE if self.bg_image.isChecked() else C.BG_SOLID
        bg.color = self.bg_color.color
        if getattr(self, "_pending_bg", None):
            bg.imagePath = self._pending_bg
        modes = ["stretch", "tile", "center", "blur"]
        bg.displayMode = modes[self.bg_mode.currentIndex()]
        bg.brightness = self.bg_brightness.value()
        self.conv.leftBubbleColor = self.left_bubble.color
        self.conv.leftFontColor = self.left_font.color
        self.conv.rightBubbleColor = self.right_bubble.color
        self.conv.rightFontColor = self.right_font.color
        clear_image_cache()
        super().accept()


class MomentDialog(QDialog):
    def __init__(self, project: Project, moment: MomentPost, palette: dict, parent=None):
        super().__init__(parent)
        self.project = project
        self.moment = moment
        self.palette_ref = palette
        self.setWindowTitle("朋友圈编辑")
        self.setMinimumWidth(480)
        self._build()

    def _build(self):
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.author = QComboBox()
        self.author.addItem("（匿名）", "")
        for ch in self.project.characters:
            self.author.addItem(ch.name, ch.id)
        idx = next((i for i in range(self.author.count())
                    if self.author.itemData(i) == self.moment.authorId), 0)
        self.author.setCurrentIndex(idx if self.moment.authorId else
                                   (1 if self.author.count() > 1 else 0))
        form.addRow("发布者：", self.author)
        self.content = QPlainTextEdit(self.moment.content)
        self.content.setFixedHeight(120)
        form.addRow("内容：", self.content)
        self.time = QLineEdit(self.moment.timeText)
        form.addRow("时间：", self.time)
        v.addLayout(form)

        # 配图（V1 仅支持 1 张，适度放大展示）
        img_box = QGroupBox("配图（最多 1 张）")
        imv = QVBoxLayout(img_box)
        self.img_preview = QLabel()
        self.img_preview.setFixedSize(160, 160)
        self.img_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._update_moment_image_preview()
        imv.addWidget(self.img_preview)
        ib = QHBoxLayout()
        self.btn_pick_image = QPushButton("选择图片")
        self.btn_pick_image.clicked.connect(self._pick_moment_image)
        self.btn_clear_image = QPushButton("清除")
        self.btn_clear_image.clicked.connect(self._clear_moment_image)
        ib.addWidget(self.btn_pick_image)
        ib.addWidget(self.btn_clear_image)
        ib.addStretch()
        imv.addLayout(ib)
        v.addWidget(img_box)

        # 点赞
        lk = QGroupBox("点赞人")
        lkv = QVBoxLayout(lk)
        self.likes_edit = QLineEdit("，".join(self.moment.likes))
        self.likes_edit.setPlaceholderText("用中文逗号分隔多个昵称")
        lkv.addWidget(self.likes_edit)
        v.addWidget(lk)

        # 评论
        cm = QGroupBox("评论")
        cmv = QVBoxLayout(cm)
        cmv.addWidget(QLabel("每行一条：昵称：内容"))
        self.comments_edit = QPlainTextEdit()
        lines = []
        for c in self.moment.comments:
            lines.append(f"{c.nickname}：{c.content}")
        self.comments_edit.setPlainText("\n".join(lines))
        self.comments_edit.setFixedHeight(120)
        cmv.addWidget(self.comments_edit)
        v.addWidget(cm)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _update_moment_image_preview(self):
        path = self.moment.images[0] if self.moment.images else ""
        if path and os.path.exists(path):
            pm = QPixmap(path)
            if not pm.isNull():
                self.img_preview.setPixmap(pm.scaled(
                    160, 160, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation))
                return
        self.img_preview.setText("（无配图）")

    def _pick_moment_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择朋友圈配图",
            "", "图片 (*.png *.jpg *.jpeg *.webp)")
        if not path:
            return
        if os.path.getsize(path) / (1024 * 1024) > C.MAX_BG_MB:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "图片过大", f"配图不能超过 {C.MAX_BG_MB}MB。")
            return
        new_path = _import_image(path, "moment")
        if new_path:
            # V1 仅保留 1 张
            self.moment.images = [new_path]
            self._update_moment_image_preview()

    def _clear_moment_image(self):
        self.moment.images = []
        self._update_moment_image_preview()

    def accept(self):
        self.moment.authorId = self.author.currentData() or ""
        self.moment.content = self.content.toPlainText()
        self.moment.timeText = self.time.text().strip() or "刚刚"
        likes = [s.strip() for s in self.likes_edit.text().split("，") if s.strip()]
        # 也支持英文逗号
        if len(self.moment.likes) == 0:
            likes = [s.strip() for s in self.likes_edit.text().replace(",", "，").split("，") if s.strip()]
        self.moment.likes = likes
        comments = []
        for line in self.comments_edit.toPlainText().split("\n"):
            line = line.strip()
            if not line:
                continue
            if "：" in line:
                nick, _, ct = line.partition("：")
            elif ":" in line:
                nick, _, ct = line.partition(":")
            else:
                nick, ct = "评论人", line
            comments.append(Comment(nickname=nick.strip(), content=ct.strip()))
        self.moment.comments = comments
        # images 已在 _pick_moment_image 时维护
        clear_image_cache()
        super().accept()
