# -*- coding: utf-8 -*-
"""主窗口：工具栏、三栏布局、信号编排、导出、主题、自动保存恢复。"""
from __future__ import annotations

import os
import json
from datetime import datetime

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QSplitter, QStatusBar, QToolBar, QWidget)


class ResolutionCombo(QComboBox):
    """工具栏分辨率选择器"""
    def __init__(self, current_key: str):
        super().__init__()
        for k in C.RESOLUTIONS:
            self.addItem(k)
        self.setCurrentText(current_key)
        self.setFixedHeight(28)
        self.setFixedWidth(180)

from . import constants as C
from .canvas_widget import CanvasScrollArea, CanvasWidget
from .exporter import (
    build_filename, default_export_dir, export_chat, export_moments)
from .icons import make_icon, app_icon_pixmap
from .models import (
    Character, Conversation, Message, MomentPost, Project, ProjectSettings)
from .panels.resource_panel import ResourcePanel
from .panels.property_panel import PropertyPanel
from .panels import dialogs
from .theme import apply_theme
from .undo_redo import UndoStack


def _recovery_path() -> str:
    base = os.path.join(os.path.expanduser("~"), "Documents", "聊天截图模拟器")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "recovery.wcp")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(C.APP_NAME)
        self.setWindowIcon(app_icon_pixmap(256))
        self.setMinimumSize(1280, 720)
        self.resize(1440, 900)

        self.project = Project(name="未命名项目")
        self.project.settings = ProjectSettings()
        self.undo = UndoStack()
        self.palette_ref = apply_theme(C.THEME_LIGHT)
        self._theme = C.THEME_LIGHT

        # 中央画布
        self.canvas = CanvasWidget(self.project)
        self.canvas_scroll = CanvasScrollArea(self.canvas)
        # 左右面板
        self.resource = ResourcePanel(self.project, self.palette_ref)
        self.props = PropertyPanel(self.project, self.palette_ref)

        # 三栏布局
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._wrap(self.resource, 260))
        splitter.addWidget(self.canvas_scroll)
        splitter.addWidget(self._wrap(self.props, 340))
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([260, 820, 340])
        self.setCentralWidget(splitter)

        self._build_toolbar()
        self._build_statusbar()
        self._connect()
        self._setup_shortcuts()
        self.resource.refresh_all()
        self.props.set_canvas_context(None)
        self._fit_canvas()

        # 自动保存
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(C.AUTOSAVE_INTERVAL_MS)
        self.autosave_timer.timeout.connect(self._autosave)
        self.autosave_timer.start()

        # 启动恢复
        QTimer.singleShot(100, self._maybe_recover)

    def _wrap(self, w: QWidget, min_w: int) -> QWidget:
        w.setMinimumWidth(min_w)
        return w

    # ---- 工具栏 ----
    def _build_toolbar(self):
        tb = QToolBar("主工具栏")
        tb.setMovable(False)
        tb.setIconSize(QSize(18, 18))
        self.addToolBar(tb)

        def act(name, text, tip, slot, checkable=False):
            a = QAction(make_icon(name, self.palette_ref["window_text"], 18), text, self)
            a.setToolTip(tip)
            a.setCheckable(checkable)
            a.triggered.connect(slot)
            tb.addAction(a)
            return a

        self.a_new = act("new", "新建", "新建项目 (Ctrl+Alt+N)", self.new_project)
        self.a_open = act("folder", "打开", "打开项目 (Ctrl+O)", self.open_project)
        self.a_save = act("save", "保存", "保存项目 (Ctrl+S)", self.save_project)
        tb.addSeparator()
        self.a_undo = act("undo", "撤销", "撤销 (Ctrl+Z)", self.undo_action)
        self.a_redo = act("redo", "重做", "重做 (Ctrl+Shift+Z)", self.redo_action)
        tb.addSeparator()
        self.a_export = act("export", "导出", "导出截图 (Ctrl+E)", self.export)

        tb.addSeparator()
        self.res_label = QLabel(" 分辨率 ")
        tb.addWidget(self.res_label)
        self.res_combo = ResolutionCombo(self.project.settings.resolution)
        self.res_combo.currentIndexChanged.connect(self._on_resolution)
        tb.addWidget(self.res_combo)

        tb.addSeparator()
        self.a_theme = act("dark", "深色", "切换亮/暗模式", self.toggle_theme, checkable=True)
        tb.addSeparator()
        self.a_about = act("settings", "关于", "关于", self.about)

        self._update_undo_state()

    def _build_statusbar(self):
        sb = QStatusBar(self)
        self.setStatusBar(sb)
        self.lbl_zoom = QLabel("缩放：—")
        self.lbl_size = QLabel("画布：—")
        self.lbl_save = QLabel("就绪")
        sb.addWidget(self.lbl_zoom)
        sb.addPermanentWidget(QLabel("  |  "))
        sb.addPermanentWidget(self.lbl_size)
        sb.addPermanentWidget(QLabel("  |  "))
        sb.addPermanentWidget(self.lbl_save)

    # ---- 信号连接 ----
    def _connect(self):
        self.resource.conversation_changed.connect(self._on_conv_selected)
        self.resource.moments_selected.connect(self._on_moments_selected)
        self.resource.character_selected.connect(self._on_char_selected)
        self.resource.data_changed.connect(self._on_data_changed)
        # 消息操作按钮
        self.resource.add_msg.clicked.connect(lambda: self._add_message(C.MSG_TEXT))
        self.resource.add_voice.clicked.connect(lambda: self._add_message(C.MSG_VOICE))
        self.resource.add_img.clicked.connect(lambda: self._add_message(C.MSG_IMAGE))
        self.resource.add_transfer.clicked.connect(lambda: self._add_message(C.MSG_TRANSFER))
        self.resource.add_time.clicked.connect(lambda: self._add_message(C.MSG_TIMESTAMP))
        self.resource.add_sys.clicked.connect(lambda: self._add_message(C.MSG_SYSTEM))
        self.resource.move_up.clicked.connect(lambda: self._move_message(-1))
        self.resource.move_dn.clicked.connect(lambda: self._move_message(1))
        self.resource.del_msg.clicked.connect(self._delete_message)

        self.canvas.message_selected.connect(self._on_canvas_select)
        self.canvas.background_clicked.connect(lambda: self._show_context(None))
        self.canvas.overflow_changed.connect(self._on_overflow)

        self.props.changed.connect(self._on_props_changed)
        self.props.edit_moment.connect(self._edit_moment)

        self.undo.changed.connect(self._update_undo_state)
        self.undo.restored.connect(self._on_restored)

    def _setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+Alt+N"), self).activated.connect(self.new_project)
        QShortcut(QKeySequence("Ctrl+O"), self).activated.connect(self.open_project)
        QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(self.save_project)
        QShortcut(QKeySequence("Ctrl+E"), self).activated.connect(self.export)
        QShortcut(QKeySequence("Ctrl+Z"), self).activated.connect(self.undo_action)
        QShortcut(QKeySequence("Ctrl+Shift+Z"), self).activated.connect(self.redo_action)
        QShortcut(QKeySequence("Ctrl+Y"), self).activated.connect(self.redo_action)
        QShortcut(QKeySequence("Ctrl+="), self).activated.connect(self.canvas.zoom_in)
        QShortcut(QKeySequence("Ctrl+-"), self).activated.connect(self.canvas.zoom_out)
        QShortcut(QKeySequence("Ctrl+0"), self).activated.connect(self._fit_canvas)

    # ---- 选择与画布 ----
    def _current_conv(self) -> Conversation | None:
        return self.project.get_conversation(self.resource._current_conv_id()) \
            if hasattr(self.resource, "_current_conv_id") else None

    def _on_conv_selected(self, cid: str):
        cv = self.project.get_conversation(cid)
        if cv is None:
            return
        self.canvas.set_conversation(cv)
        self.props.set_canvas_context(cv)
        self._update_size_label()

    def _on_moments_selected(self):
        self.canvas.set_moments(self.project.moments)
        self.props.set_moment(self.project.moments[0] if self.project.moments else None)

    def _on_char_selected(self, cid: str):
        # 角色选中暂不切换画布
        pass

    def _on_canvas_select(self, mid: str):
        cv = self._current_conv()
        if cv is None:
            return
        msg = next((m for m in cv.messages if m.id == mid), None)
        self.props.set_message(msg, cv)

    def _show_context(self, _msg):
        cv = self._current_conv()
        self.props.set_canvas_context(cv)

    def _on_overflow(self, overflow: bool):
        if overflow:
            self.lbl_save.setText("⚠ 内容超出画布，导出将截断")
        else:
            self.lbl_save.setText("就绪")

    # ---- 消息操作 ----
    def _add_message(self, mtype: str):
        cv = self._current_conv()
        if cv is None:
            QMessageBox.information(self, "提示", "请先选择或新建一个会话。")
            return
        msg = Message(type=mtype, content="")
        # 默认发送方
        if mtype in (C.MSG_TIMESTAMP, C.MSG_SYSTEM):
            msg.content = "下午 12:34" if mtype == C.MSG_TIMESTAMP else "你已添加了对方，现在可以开始聊天了"
            msg.senderId = ""
            msg.side = "left"
        else:
            if cv.type == C.CHAT_GROUP:
                msg.senderId = cv.rightId or (cv.participantIds[0] if cv.participantIds else "")
                msg.side = "right" if msg.senderId == cv.rightId else "left"
            else:
                msg.senderId = cv.rightId or cv.leftId
                msg.side = "right" if cv.rightId else "left"
            if mtype == C.MSG_VOICE:
                msg.voiceDuration = 5
                msg.content = ""
            elif mtype == C.MSG_TRANSFER:
                msg.transferAmount = "0.01"
                msg.transferNote = "转账"
            elif mtype == C.MSG_IMAGE:
                # 图片消息默认无图，会显示占位
                msg.content = ""
        cv.messages.append(msg)
        self._on_data_changed()
        self.canvas.refresh()
        self.canvas.set_selected(msg.id)
        self.props.set_message(msg, cv)

    def _selected_msg_index(self) -> int:
        cv = self._current_conv()
        if cv is None:
            return -1
        sel = getattr(self.canvas, "_selected", None)
        if not sel:
            return -1
        for i, m in enumerate(cv.messages):
            if m.id == sel:
                return i
        return -1

    def _move_message(self, delta: int):
        cv = self._current_conv()
        if cv is None:
            return
        i = self._selected_msg_index()
        if i < 0:
            return
        j = i + delta
        if j < 0 or j >= len(cv.messages):
            return
        cv.messages[i], cv.messages[j] = cv.messages[j], cv.messages[i]
        self._on_data_changed()
        self.canvas.refresh()

    def _delete_message(self):
        cv = self._current_conv()
        if cv is None:
            return
        i = self._selected_msg_index()
        if i < 0:
            return
        if QMessageBox.question(self, "删除消息", "确定删除该消息？") != QMessageBox.StandardButton.Yes:
            return
        cv.messages.pop(i)
        self.canvas.set_selected(None)
        self._on_data_changed()
        self.canvas.refresh()
        self.props.set_canvas_context(cv)

    # ---- 数据变更 ----
    def _on_data_changed(self):
        self.undo.snapshot(self.project)
        self.canvas.refresh()
        self._autosave()

    def _on_props_changed(self):
        self.canvas.refresh()
        # 不每次属性微调都压栈，由 leave/焦点变化统一；这里仅刷新画布与轻量自动保存
        self._autosave()

    def _on_restored(self):
        self.resource.refresh_all()
        cv = self._current_conv()
        self.canvas.set_conversation(cv)
        self.props.set_canvas_context(cv)

    def _on_resolution(self):
        key = self.res_combo.currentText()
        self.project.settings.resolution = key
        self.canvas._cache = None
        self.canvas.update_geometry()
        self._fit_canvas()
        self._update_size_label()
        self.canvas.refresh()

    def _update_size_label(self):
        w, h = C.RESOLUTIONS.get(self.project.settings.resolution, (1080, 2376))
        self.lbl_size.setText(f"画布：{w}×{h}")
        self.lbl_zoom.setText(f"缩放：{int(self.canvas.zoom * 100)}%")

    def _fit_canvas(self):
        self.canvas.fit_to_view(self.canvas_scroll.viewport().width() - 24,
                                self.canvas_scroll.viewport().height() - 24)
        self._update_size_label()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.canvas._fit:
            self._fit_canvas()

    # ---- 文件操作 ----
    def new_project(self):
        if self._confirm_discard():
            self.project = Project(name="未命名项目")
            self.project.settings = ProjectSettings()
            self.canvas.set_project(self.project)
            self.resource.project = self.project
            self.props.project = self.project
            self.resource.refresh_all()
            self.props.set_canvas_context(None)
            self.undo.reset(self.project)

    def open_project(self):
        self.activateWindow()
        dlg = QFileDialog(self, "打开项目",
            os.path.join(os.path.expanduser("~"), "Documents"),
            "项目文件 (*.wcp)")
        dlg.setFileMode(QFileDialog.FileMode.ExistingFile)
        dlg.setAcceptMode(QFileDialog.AcceptMode.AcceptOpen)
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        if dlg.exec() != QFileDialog.DialogCode.Accepted:
            return
        files = dlg.selectedFiles()
        if not files:
            return
        path = files[0]
        try:
            p = Project.load_from_file(path)
        except Exception as e:
            QMessageBox.critical(self, "打开失败", f"无法读取项目文件：\n{e}")
            return
        self.project = p
        self.canvas.set_project(p)
        self.resource.project = p
        self.props.project = p
        self.resource.refresh_all()
        self.props.set_canvas_context(None)
        self.undo.reset(p)
        self._apply_theme()

    def save_project(self):
        path = self.project.filePath
        if not path:
            self.activateWindow()
            # 使用 QFileDialog 直接构造，确保模态与置顶行为正确
            dlg = QFileDialog(self, "保存项目",
                os.path.join(os.path.expanduser("~"), "Documents"),
                "项目文件 (*.wcp)")
            dlg.setFileMode(QFileDialog.FileMode.AnyFile)
            dlg.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
            dlg.setDefaultSuffix("wcp")
            dlg.setWindowModality(Qt.WindowModality.WindowModal)
            if dlg.exec() != QFileDialog.DialogCode.Accepted:
                return
            files = dlg.selectedFiles()
            if not files:
                return
            path = files[0]
            if not path.lower().endswith(".wcp"):
                path += ".wcp"
        try:
            self.project.save_to_file(path)
            self.project.filePath = path
            self.lbl_save.setText(f"已保存：{os.path.basename(path)}")
        except Exception as e:
            QMessageBox.critical(self, "保存失败", str(e))

    def export(self):
        if self.canvas._mode == "moments":
            self._export_moments()
        else:
            self._export_chat()

    def _export_chat(self):
        cv = self._current_conv()
        if cv is None:
            QMessageBox.information(self, "导出", "请先选择一个会话。")
            return
        renderer = self.canvas._renderer()
        layout = renderer.layout() if renderer is not None else None
        if layout and layout.overflow:
            if QMessageBox.question(self, "内容超出",
                "内容超出画布高度，超出部分将被截断。是否继续导出？") != QMessageBox.StandardButton.Yes:
                return
        out_dir = default_export_dir()
        os.makedirs(out_dir, exist_ok=True)
        fname = build_filename(cv.title or "未命名", "png")
        self.activateWindow()
        dlg = QFileDialog(self, "导出截图", os.path.join(out_dir, fname),
            "PNG 图片 (*.png);;JPG 图片 (*.jpg)")
        dlg.setFileMode(QFileDialog.FileMode.AnyFile)
        dlg.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        if dlg.exec() != QFileDialog.DialogCode.Accepted:
            return
        files = dlg.selectedFiles()
        if not files:
            return
        path = files[0]
        ext = "JPG" if path.lower().endswith(".jpg") else "PNG"
        w, h = C.RESOLUTIONS.get(self.project.settings.resolution, (1080, 2376))
        if export_chat(self.project, cv, w, h, path, ext):
            QMessageBox.information(self, "导出成功", f"已保存到：\n{path}")
            if QMessageBox.question(self, "打开文件夹", "是否打开所在文件夹？") == QMessageBox.StandardButton.Yes:
                import subprocess
                if os.name == "nt":
                    subprocess.Popen(["explorer", "/select,", path])
        else:
            QMessageBox.critical(self, "导出失败", "导出失败，请重试。")

    def _export_moments(self):
        out_dir = default_export_dir()
        os.makedirs(out_dir, exist_ok=True)
        fname = build_filename("朋友圈", "png")
        self.activateWindow()
        dlg = QFileDialog(self, "导出朋友圈", os.path.join(out_dir, fname),
            "PNG 图片 (*.png);;JPG 图片 (*.jpg)")
        dlg.setFileMode(QFileDialog.FileMode.AnyFile)
        dlg.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        if dlg.exec() != QFileDialog.DialogCode.Accepted:
            return
        files = dlg.selectedFiles()
        if not files:
            return
        path = files[0]
        ext = "JPG" if path.lower().endswith(".jpg") else "PNG"
        w, h = C.RESOLUTIONS.get(self.project.settings.resolution, (1080, 2376))
        if export_moments(self.project, self.project.moments, w, h, path, ext):
            QMessageBox.information(self, "导出成功", f"已保存到：\n{path}")
        else:
            QMessageBox.critical(self, "导出失败", "导出失败。")

    def _edit_moment(self, mid: str):
        m = next((x for x in self.project.moments if x.id == mid), None)
        if m and dialogs.MomentDialog(self.project, m, self.palette_ref, self).exec():
            self.resource.refresh_moments()
            self._on_data_changed()
            self.canvas.refresh()

    # ---- 撤销/重做 ----
    def undo_action(self):
        if self.undo.undo(self.project):
            self.canvas.refresh()
            self.resource.refresh_all()

    def redo_action(self):
        if self.undo.redo(self.project):
            self.canvas.refresh()
            self.resource.refresh_all()

    def _update_undo_state(self):
        self.a_undo.setEnabled(self.undo.can_undo())
        self.a_redo.setEnabled(self.undo.can_redo())

    def _confirm_discard(self) -> bool:
        if not self.project.characters and not self.project.conversations and not self.project.moments:
            return True
        return QMessageBox.question(self, "新建项目",
            "当前内容未保存，确定新建并丢弃当前内容？") == QMessageBox.StandardButton.Yes

    # ---- 主题 ----
    def toggle_theme(self):
        self._theme = C.THEME_DARK if self._theme == C.THEME_LIGHT else C.THEME_LIGHT
        self._apply_theme()

    def _apply_theme(self):
        self.palette_ref = apply_theme(self._theme)
        self.resource.set_palette(self.palette_ref)
        self.props.set_palette(self.palette_ref)
        self.canvas.refresh()
        # 重建工具栏图标颜色
        self._rebuild_toolbar_icons()
        self.canvas_scroll.setBackgroundRole(self.canvas.backgroundRole())
        self.canvas.update()

    def _rebuild_toolbar_icons(self):
        col = self.palette_ref["window_text"]
        for action, name in [(self.a_new, "new"), (self.a_open, "folder"),
                             (self.a_save, "save"), (self.a_undo, "undo"),
                             (self.a_redo, "redo"), (self.a_export, "export"),
                             (self.a_theme, "dark" if self._theme == C.THEME_LIGHT else "light"),
                             (self.a_about, "settings")]:
            action.setIcon(make_icon(name, col, 18))

    # ---- 自动保存/恢复 ----
    def _autosave(self):
        try:
            self.project.save_to_file(_recovery_path())
            self.lbl_save.setText(f"自动保存 {datetime.now().strftime('%H:%M:%S')}")
        except Exception:
            pass

    def _maybe_recover(self):
        path = _recovery_path()
        if not os.path.exists(path):
            return
        try:
            p = Project.load_from_file(path)
        except Exception:
            return
        if not p.characters and not p.conversations and not p.moments:
            return
        if QMessageBox.question(self, "恢复未保存项目",
            "检测到上次未保存的项目，是否恢复？") == QMessageBox.StandardButton.Yes:
            self.project = p
            self.canvas.set_project(p)
            self.resource.project = p
            self.props.project = p
            self.resource.refresh_all()
            self.props.set_canvas_context(None)
            self.undo.reset(p)
            self._apply_theme()
        else:
            try:
                os.remove(path)
            except Exception:
                pass

    def closeEvent(self, event):
        self._autosave()
        super().closeEvent(event)

    def about(self):
        QMessageBox.about(self, C.APP_NAME,
            f"<h3>{C.APP_NAME}</h3>"
            f"<p>版本 {C.APP_VERSION}</p>"
            f"<p>基于 PySide6 构建，用于快速生成高仿真微信聊天与朋友圈截图。</p>"
            f"<p>所有数据仅保存在本地，不上传网络。</p>"
            f"<p>请勿用于造谣、诈骗等违法用途。</p>")
