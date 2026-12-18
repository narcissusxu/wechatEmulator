# -*- coding: utf-8 -*-
"""撤销/重做栈：基于项目状态快照（JSON 字符串）实现，简单可靠。

每次"有意义的状态变更"前/后压栈一个快照；undo/redo 切换快照并通知外部刷新。
"""
from PySide6.QtCore import QObject, Signal

from . import constants as C
from .models import Project


class UndoStack(QObject):
    """项目快照栈。snapshot 由调用方在变更后调用 push 获取最新状态。"""
    changed = Signal()      # 栈变化（canUndo/canRedo 变化）
    restored = Signal()     # 已恢复某状态，调用方需据此重建 UI

    def __init__(self):
        super().__init__()
        self._undo: list[str] = []
        self._redo: list[str] = []
        self._current: str = ""

    def reset(self, project: Project):
        self._undo.clear()
        self._redo.clear()
        self._current = project.to_json()
        self.changed.emit()

    def snapshot(self, project: Project):
        """在状态变更后调用，记录新状态。"""
        snap = project.to_json()
        if snap == self._current:
            return
        self._undo.append(self._current)
        if len(self._undo) > C.UNDO_LIMIT:
            self._undo.pop(0)
        self._redo.clear()
        self._current = snap
        self.changed.emit()

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo(self, project: Project) -> bool:
        if not self._undo:
            return False
        self._redo.append(self._current)
        self._current = self._undo.pop()
        self._apply_current(project)
        self.changed.emit()
        return True

    def redo(self, project: Project) -> bool:
        if not self._redo:
            return False
        self._undo.append(self._current)
        self._current = self._redo.pop()
        self._apply_current(project)
        self.changed.emit()
        return True

    def _apply_current(self, project: Project):
        data = Project.from_json(self._current)
        project.characters = data.characters
        project.conversations = data.conversations
        project.moments = data.moments
        project.settings = data.settings
        project.name = data.name
        self.restored.emit()
