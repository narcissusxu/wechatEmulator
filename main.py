# -*- coding: utf-8 -*-
"""微信聊天截图模拟器 - 入口

启动时展示用户协议（首次），之后进入主界面。
"""
import sys
import os

# 确保高 DPI 缩放
os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "1")

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon

from app.main_window import MainWindow
from app.icons import app_icon_pixmap


USER_AGREEMENT = (
    "欢迎使用微信聊天截图模拟器（下称“本软件”）。\n\n"
    "本软件仅用于内容创作、教学演示与 UI 原型设计。\n"
    "请勿使用本软件生成的内容从事造谣、诈骗、诽谤等违法行为。\n"
    "用户须对所生成内容的真实性负责，开发者不承担任何法律责任。\n\n"
    "所有数据仅保存在本地，不上传网络。"
)


def show_agreement(app: QApplication) -> bool:
    """首次启动展示用户协议，返回是否同意。"""
    from PySide6.QtWidgets import QMessageBox
    agree_file = os.path.join(os.path.expanduser("~"), "Documents",
                              "聊天截图模拟器", "agreed.txt")
    if os.path.exists(agree_file):
        return True
    box = QMessageBox()
    box.setWindowTitle("用户协议与免责声明")
    box.setIcon(QMessageBox.Icon.Information)
    box.setText(USER_AGREEMENT)
    agree_btn = box.addButton("我同意并遵守", QMessageBox.ButtonRole.AcceptRole)
    box.addButton("退出", QMessageBox.ButtonRole.RejectRole)
    box.exec()
    if box.clickedButton() is agree_btn:
        os.makedirs(os.path.dirname(agree_file), exist_ok=True)
        with open(agree_file, "w", encoding="utf-8") as f:
            f.write("agreed")
        return True
    return False


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("微信聊天截图模拟器")
    app.setWindowIcon(QIcon(app_icon_pixmap(256)))
    app.setStyle("Fusion")

    if not show_agreement(app):
        sys.exit(0)

    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
