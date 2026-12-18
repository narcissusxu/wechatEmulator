# -*- coding: utf-8 -*-
"""打包脚本：生成应用图标 + PyInstaller 打包为免安装 exe。

用法：
    python build.py

产物：dist/微信聊天截图模拟器.exe（双击即可运行，无需安装）
依赖：pip install pyinstaller
"""
import os
import subprocess
import sys

APP_NAME = "微信聊天截图模拟器"
ROOT = os.path.dirname(os.path.abspath(__file__))


def generate_icon():
    """用 Qt 将 SVG 应用图标渲染并保存为多尺寸 ICO/PNG。"""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    try:
        from PySide6.QtWidgets import QApplication
        from PySide6.QtGui import QImage
        app = QApplication(sys.argv)
        from app.icons import app_icon_pixmap
        icon_dir = os.path.join(ROOT, "build_assets")
        os.makedirs(icon_dir, exist_ok=True)
        # 多尺寸 PNG
        for size in (16, 32, 48, 64, 128, 256):
            pm = app_icon_pixmap(size)
            pm.toImage().save(os.path.join(icon_dir, f"icon_{size}.png"), "png")
        # ICO（Qt 支持 ICO 输出，需用 QImage + 小写 'ico'）
        ico_path = os.path.join(icon_dir, "app.ico")
        img = app_icon_pixmap(256).toImage()
        img.save(ico_path, "ico")
        app.quit()
        if os.path.exists(ico_path):
            print("图标已生成：", ico_path)
            return ico_path
        print("图标生成失败：文件未创建")
        return None
    except Exception as e:
        print("图标生成失败：", e)
        return None


def build(ico_path):
    # 隐式导入（确保 PyInstaller 收集 SVG 渲染等模块）
    hidden = [
        "PySide6.QtSvg", "PySide6.QtSvgWidgets", "PySide6.QtOpenGL",
    ]
    hidden_args = [a for h in hidden for a in ("--hidden-import", h)]

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--windowed",
        "--name", APP_NAME,
        "--distpath", os.path.join(ROOT, "dist"),
        "--workpath", os.path.join(ROOT, "build"),
        "--specpath", os.path.join(ROOT, "build"),
        # PyInstaller 的 PySide6 hook 会自动收集 platforms/imageformats/styles 等插件
    ] + hidden_args
    if ico_path and os.path.exists(ico_path):
        cmd += ["--icon", ico_path]
    cmd.append(os.path.join(ROOT, "main.py"))

    print("执行：", " ".join(cmd))
    return subprocess.call(cmd, cwd=ROOT)


def main():
    print("== 1. 生成图标 ==")
    ico_path = generate_icon()
    print("== 2. PyInstaller 打包 ==")
    rc = build(ico_path)
    if rc != 0:
        print("打包失败，请检查上方日志。")
        sys.exit(rc)
    out = os.path.join(ROOT, "dist", APP_NAME + ".exe")
    if os.path.exists(out):
        size_mb = os.path.getsize(out) / (1024 * 1024)
        print(f"\n打包成功：{out}（{size_mb:.1f} MB）")
        print("双击即可运行，无需安装。")
    else:
        print("未找到输出 exe，请检查日志。")


if __name__ == "__main__":
    main()
