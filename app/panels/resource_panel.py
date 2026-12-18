# -*- coding: utf-8 -*-
"""左侧资源库面板：角色 / 会话 / 朋友圈三个 Tab。

负责列表展示、新建/编辑/删除/复制、选择当前编辑对象。
通过信号通知主窗口切换画布内容与选中项。
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMenu, QPushButton, QStackedWidget,
    QTabWidget, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
    QWidget)

from .. import constants as C
from ..icons import make_icon, make_pixmap
from ..models import (
    Character, Conversation, MomentPost, Project)
from ..models import new_id
from . import dialogs


class IconButton(QPushButton):
    """图标 + 文字按钮，统一风格。"""
    def __init__(self, icon_name: str, text: str, palette: dict, parent=None):
        super().__init__(parent)
        self.setText(text)
        self.setIcon(make_icon(icon_name, palette["window_text"], 16))
        self.setIconSize(QSize(16, 16))


class ResourcePanel(QWidget):
    """左侧资源库"""
    # 选择会话/朋友圈/角色 变化
    conversation_changed = Signal(str)        # 会话 id
    moments_selected = Signal()                # 选中朋友圈列表
    character_selected = Signal(str)           # 角色选中（编辑）
    request_edit_character = Signal(str)
    data_changed = Signal()                    # 任意数据变更

    def __init__(self, project: Project, palette: dict, parent=None):
        super().__init__(parent)
        self.project = project
        self.palette_ref = palette
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._character_tab(), "")
        self.tabs.addTab(self._conversation_tab(), "")
        self.tabs.addTab(self._moments_tab(), "")
        self.tabs.setTabIcon(0, make_icon("character", self.palette_ref["window_text"], 16))
        self.tabs.setTabIcon(1, make_icon("group_chat", self.palette_ref["window_text"], 16))
        self.tabs.setTabIcon(2, make_icon("moments", self.palette_ref["window_text"], 16))
        self.tabs.setTabToolTip(0, "角色")
        self.tabs.setTabToolTip(1, "会话")
        self.tabs.setTabToolTip(2, "朋友圈")
        layout.addWidget(self.tabs)

        self.add_btn = IconButton("plus", "新建", self.palette_ref)
        self.add_btn.setProperty("accent", True)
        self.add_btn.clicked.connect(self._on_new)
        layout.addWidget(self.add_btn)

    # ---- 角色页 ----
    def _character_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        self.char_search = QLineEdit()
        self.char_search.setPlaceholderText("搜索昵称…")
        self.char_search.textChanged.connect(self._filter_characters)
        v.addWidget(self.char_search)
        self.char_list = QListWidget()
        self.char_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.char_list.itemSelectionChanged.connect(self._on_char_select)
        self.char_list.customContextMenuRequested.connect(self._char_menu)
        self.char_list.itemDoubleClicked.connect(self._edit_char)
        v.addWidget(self.char_list)
        return w

    def _filter_characters(self):
        kw = self.char_search.text().strip()
        for i in range(self.char_list.count()):
            it = self.char_list.item(i)
            cid = it.data(Qt.ItemDataRole.UserRole)
            ch = self.project.get_character(cid)
            it.setHidden(bool(kw and ch and kw not in ch.name))

    def refresh_characters(self):
        cur = self._current_char_id()
        self.char_list.clear()
        for ch in self.project.characters:
            it = QListWidgetItem(ch.name or "（未命名）")
            it.setData(Qt.ItemDataRole.UserRole, ch.id)
            if ch.avatar:
                from ..renderer import _avatar_pixmap
                pm = _avatar_pixmap(ch, 36)
                it.setIcon(QIcon(pm))
            self.char_list.addItem(it)
        if cur:
            self._select_char_by_id(cur)

    def _current_char_id(self) -> str:
        items = self.char_list.selectedItems()
        return items[0].data(Qt.ItemDataRole.UserRole) if items else ""

    def _on_char_select(self):
        cid = self._current_char_id()
        if cid:
            self.character_selected.emit(cid)

    def _select_char_by_id(self, cid: str):
        for i in range(self.char_list.count()):
            if self.char_list.item(i).data(Qt.ItemDataRole.UserRole) == cid:
                self.char_list.setCurrentRow(i)
                return

    def _char_menu(self, pos):
        it = self.char_list.itemAt(pos)
        menu = QMenu(self)
        a_edit = QAction("编辑", self)
        a_copy = QAction("复制", self)
        a_del = QAction("删除", self)
        menu.addAction(a_edit)
        menu.addAction(a_copy)
        menu.addAction(a_del)
        if it is None:
            for a in (a_edit, a_copy, a_del):
                a.setEnabled(False)
        action = menu.exec(self.char_list.mapToGlobal(pos))
        cid = it.data(Qt.ItemDataRole.UserRole) if it else ""
        if action == a_edit and cid:
            self._edit_char(it)
        elif action == a_copy and cid:
            ch = self.project.get_character(cid)
            if ch:
                import copy
                nc = Character.from_dict(ch.to_dict())
                nc.id = new_id()
                nc.name = ch.name + " 副本"
                self.project.characters.append(nc)
                self.refresh_characters()
                self.data_changed.emit()
        elif action == a_del and cid:
            ch = self.project.get_character(cid)
            if not ch:
                return
            used = self._char_in_use(cid)
            tip = f"确定删除角色「{ch.name}」？"
            if used:
                tip += "\n该角色正在会话/朋友圈中使用，删除后相关消息将丢失昵称。"
            from PySide6.QtWidgets import QMessageBox
            if QMessageBox.question(self, "删除角色", tip) != QMessageBox.StandardButton.Yes:
                return
            self.project.characters = [c for c in self.project.characters if c.id != cid]
            self.refresh_characters()
            self.data_changed.emit()

    def _char_in_use(self, cid: str) -> bool:
        for cv in self.project.conversations:
            if cid in cv.participantIds or cv.leftId == cid or cv.rightId == cid:
                return True
            for m in cv.messages:
                if m.senderId == cid:
                    return True
        for m in self.project.moments:
            if m.authorId == cid:
                return True
        return False

    def _edit_char(self, _it=None):
        cid = self._current_char_id()
        if not cid:
            return
        ch = self.project.get_character(cid)
        if ch:
            if dialogs.CharacterDialog(self.project, ch, self.palette_ref, self).exec():
                self.refresh_characters()
                self.data_changed.emit()

    # ---- 会话页 ----
    def _conversation_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        self.conv_list = QListWidget()
        self.conv_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.conv_list.itemSelectionChanged.connect(self._on_conv_select)
        self.conv_list.customContextMenuRequested.connect(self._conv_menu)
        self.conv_list.itemDoubleClicked.connect(self._edit_conv)
        v.addWidget(self.conv_list)
        # 消息操作工具条
        bar = QHBoxLayout()
        self.add_msg = QToolButton()
        self.add_msg.setText("+消息")
        self.add_msg.setToolTip("新增文本消息")
        self.add_voice = QToolButton()
        self.add_voice.setText("语音")
        self.add_voice.setToolTip("新增语音消息")
        self.add_img = QToolButton()
        self.add_img.setText("图片")
        self.add_img.setToolTip("新增图片消息")
        self.add_transfer = QToolButton()
        self.add_transfer.setText("转账")
        self.add_transfer.setToolTip("新增转账消息")
        self.add_time = QToolButton()
        self.add_time.setText("时间戳")
        self.add_sys = QToolButton()
        self.add_sys.setText("系统")
        self.move_up = QToolButton()
        self.move_up.setIcon(make_icon("up", self.palette_ref["window_text"], 14))
        self.move_up.setToolTip("上移")
        self.move_dn = QToolButton()
        self.move_dn.setIcon(make_icon("down", self.palette_ref["window_text"], 14))
        self.move_dn.setToolTip("下移")
        self.del_msg = QToolButton()
        self.del_msg.setIcon(make_icon("delete", self.palette_ref["danger"], 14))
        self.del_msg.setToolTip("删除消息")
        for b in (self.add_msg, self.add_voice, self.add_img, self.add_transfer,
                  self.add_time, self.add_sys):
            bar.addWidget(b)
        bar.addStretch()
        for b in (self.move_up, self.move_dn, self.del_msg):
            bar.addWidget(b)
        wrap = QWidget()
        wrap.setLayout(bar)
        v.addWidget(wrap)
        return w

    def refresh_conversations(self):
        cur = self._current_conv_id()
        self.conv_list.clear()
        for cv in self.project.conversations:
            label = ("群 " if cv.type == C.CHAT_GROUP else "单 ") + (cv.title or "未命名")
            it = QListWidgetItem(label)
            it.setData(Qt.ItemDataRole.UserRole, cv.id)
            self.conv_list.addItem(it)
        if cur:
            self._select_conv_by_id(cur)

    def _current_conv_id(self) -> str:
        items = self.conv_list.selectedItems()
        return items[0].data(Qt.ItemDataRole.UserRole) if items else ""

    def _on_conv_select(self):
        cid = self._current_conv_id()
        if cid:
            self.conversation_changed.emit(cid)

    def _select_conv_by_id(self, cid: str):
        for i in range(self.conv_list.count()):
            if self.conv_list.item(i).data(Qt.ItemDataRole.UserRole) == cid:
                self.conv_list.setCurrentRow(i)
                return

    def _conv_menu(self, pos):
        it = self.conv_list.itemAt(pos)
        menu = QMenu(self)
        a_edit = QAction("编辑会话属性", self)
        a_swap = QAction("互换左右角色", self)
        a_copy = QAction("复制会话", self)
        a_del = QAction("删除会话", self)
        a_exp = QAction("设为当前会话", self)
        menu.addAction(a_exp)
        menu.addAction(a_edit)
        menu.addAction(a_swap)
        menu.addAction(a_copy)
        menu.addAction(a_del)
        if it is None:
            for a in (a_exp, a_edit, a_swap, a_copy, a_del):
                a.setEnabled(False)
        action = menu.exec(self.conv_list.mapToGlobal(pos))
        cid = it.data(Qt.ItemDataRole.UserRole) if it else ""
        cv = self.project.get_conversation(cid) if cid else None
        if not cv:
            return
        if action == a_exp:
            self.conversation_changed.emit(cid)
        elif action == a_edit:
            self._edit_conv(it)
        elif action == a_swap:
            self._swap_roles(cv)
        elif action == a_copy:
            nc = Conversation.from_dict(cv.to_dict())
            nc.id = new_id()
            nc.title = cv.title + " 副本"
            self.project.conversations.append(nc)
            self.refresh_conversations()
            self.data_changed.emit()
        elif action == a_del:
            from PySide6.QtWidgets import QMessageBox
            if QMessageBox.question(self, "删除会话",
                                     f"确定删除会话「{cv.title}」？") == QMessageBox.StandardButton.Yes:
                self.project.conversations = [c for c in self.project.conversations if c.id != cid]
                self.refresh_conversations()
                self.data_changed.emit()

    def _edit_conv(self, _it=None):
        cid = self._current_conv_id()
        if not cid:
            return
        cv = self.project.get_conversation(cid)
        if cv and dialogs.ConversationDialog(self.project, cv, self.palette_ref, self).exec():
            self.refresh_conversations()
            self.data_changed.emit()

    def _swap_roles(self, cv: Conversation):
        cv.leftId, cv.rightId = cv.rightId, cv.leftId
        for m in cv.messages:
            if m.side == "left":
                m.side = "right"
            elif m.side == "right":
                m.side = "left"
        self.data_changed.emit()

    # ---- 朋友圈页 ----
    def _moments_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        self.moments_list = QListWidget()
        self.moments_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.moments_list.itemSelectionChanged.connect(self._on_moments_select)
        self.moments_list.customContextMenuRequested.connect(self._moment_menu)
        self.moments_list.itemDoubleClicked.connect(self._edit_moment)
        v.addWidget(self.moments_list)
        return w

    def refresh_moments(self):
        cur = self._current_moment_id()
        self.moments_list.clear()
        for m in self.project.moments:
            name = self._moment_author_name(m)
            preview = (m.content[:16] + "…") if len(m.content) > 16 else m.content
            it = QListWidgetItem(f"{name}：{preview}")
            it.setData(Qt.ItemDataRole.UserRole, m.id)
            self.moments_list.addItem(it)
        if cur:
            for i in range(self.moments_list.count()):
                if self.moments_list.item(i).data(Qt.ItemDataRole.UserRole) == cur:
                    self.moments_list.setCurrentRow(i)
                    break

    def _moment_author_name(self, m: MomentPost) -> str:
        ch = self.project.get_character(m.authorId)
        return ch.name if ch else (m.authorName or "匿名")

    def _current_moment_id(self) -> str:
        items = self.moments_list.selectedItems()
        return items[0].data(Qt.ItemDataRole.UserRole) if items else ""

    def _on_moments_select(self):
        self.moments_selected.emit()

    def _moment_menu(self, pos):
        it = self.moments_list.itemAt(pos)
        menu = QMenu(self)
        a_edit = QAction("编辑", self)
        a_del = QAction("删除", self)
        a_up = QAction("上移", self)
        a_dn = QAction("下移", self)
        menu.addAction(a_edit)
        menu.addAction(a_up)
        menu.addAction(a_dn)
        menu.addAction(a_del)
        if it is None:
            for a in (a_edit, a_del, a_up, a_dn):
                a.setEnabled(False)
        action = menu.exec(self.moments_list.mapToGlobal(pos))
        mid = it.data(Qt.ItemDataRole.UserRole) if it else ""
        if not mid:
            return
        idx = next((i for i, m in enumerate(self.project.moments) if m.id == mid), -1)
        if idx < 0:
            return
        if action == a_edit:
            self._edit_moment(it)
        elif action == a_del:
            from PySide6.QtWidgets import QMessageBox
            if QMessageBox.question(self, "删除朋友圈", "确定删除该条朋友圈？") == QMessageBox.StandardButton.Yes:
                self.project.moments.pop(idx)
                self.refresh_moments()
                self.data_changed.emit()
        elif action == a_up and idx > 0:
            self.project.moments.insert(idx - 1, self.project.moments.pop(idx))
            self.refresh_moments()
            self.data_changed.emit()
        elif action == a_dn and idx < len(self.project.moments) - 1:
            self.project.moments.insert(idx + 1, self.project.moments.pop(idx))
            self.refresh_moments()
            self.data_changed.emit()

    def _edit_moment(self, _it=None):
        mid = self._current_moment_id()
        if not mid:
            return
        m = next((x for x in self.project.moments if x.id == mid), None)
        if m and dialogs.MomentDialog(self.project, m, self.palette_ref, self).exec():
            self.refresh_moments()
            self.data_changed.emit()

    # ---- 新建 ----
    def _on_new(self):
        idx = self.tabs.currentIndex()
        if idx == 0:
            ch = Character(name="新角色")
            if dialogs.CharacterDialog(self.project, ch, self.palette_ref, self).exec():
                self.project.characters.append(ch)
                self.refresh_characters()
                self.data_changed.emit()
        elif idx == 1:
            cv = Conversation(title="新会话", type=C.CHAT_SINGLE)
            if dialogs.ConversationDialog(self.project, cv, self.palette_ref, self).exec():
                self.project.conversations.append(cv)
                self.refresh_conversations()
                self.data_changed.emit()
                self.conversation_changed.emit(cv.id)
        else:
            m = MomentPost(content="新的朋友圈内容")
            if dialogs.MomentDialog(self.project, m, self.palette_ref, self).exec():
                self.project.moments.append(m)
                self.refresh_moments()
                self.data_changed.emit()
                self.moments_selected.emit()

    def refresh_all(self):
        self.refresh_characters()
        self.refresh_conversations()
        self.refresh_moments()

    def set_palette(self, palette: dict):
        self.palette_ref = palette
        self.add_btn.setIcon(make_icon("plus", palette["window_text"], 16))
        self.tabs.setTabIcon(0, make_icon("character", palette["window_text"], 16))
        self.tabs.setTabIcon(1, make_icon("group_chat", palette["window_text"], 16))
        self.tabs.setTabIcon(2, make_icon("moments", palette["window_text"], 16))
        self.move_up.setIcon(make_icon("up", palette["window_text"], 14))
        self.move_dn.setIcon(make_icon("down", palette["window_text"], 14))
        self.del_msg.setIcon(make_icon("delete", palette["danger"], 14))
