# -*- coding: utf-8 -*-
"""全局常量与默认配置"""
from PySide6.QtCore import QSizeF
from PySide6.QtGui import QColor

APP_NAME = "微信聊天截图模拟器"
APP_VERSION = "1.1.0"

# 导出分辨率预设：名称 -> (宽, 高)
RESOLUTIONS = {
    "1080x2376 (竖屏)": (1080, 2376),
    "2560x1440 (2K 横屏)": (2560, 1440),
}
DEFAULT_RESOLUTION_KEY = "1080x2376 (竖屏)"

# 默认 WeChat 风格配色（浅色）
DEFAULT_COLORS = {
    "left_bubble": "#FFFFFF",       # 对方气泡（白）
    "left_font": "#333333",          # 对方字体
    "right_bubble": "#95EC69",       # 我方气泡（微信绿）
    "right_font": "#333333",         # 我方字体
    "chat_bg": "#EDEDED",            # 聊天背景
    "header_bg": "#EDEDED",          # 顶部栏背景
    "header_font": "#181818",        # 顶部栏字体
    "timestamp": "#B2B2B2",          # 时间戳灰
    "system": "#B2B2B2",             # 系统提示灰
    "voice_font": "#333333",         # 语音时长字
    "voice_icon": "#333333",         # 语音图标
    "nickname_font": "#576B95",      # 群聊昵称蓝
    "unread_dot": "#FA5151",         # 未读红点
    "moment_bg": "#EDEDED",          # 朋友圈背景
    "moment_card": "#FFFFFF",        # 朋友圈卡片背景
    "moment_font": "#353535",        # 朋友圈正文
    "moment_link": "#576B95",        # 朋友圈点赞/昵称链接色
    "moment_meta": "#888888",        # 朋友圈时间/操作灰
    "page_bg": "#1F1F1F",            # 深色画布外背景
}

# 画布外中性背景（画布缩放显示时的外层底色）
CANVAS_OUTER_BG_LIGHT = "#5B5B5B"
CANVAS_OUTER_BG_DARK = "#1A1A1A"

# 字体
DEFAULT_FONT_FAMILY = "Microsoft YaHei"  # 微软雅黑

# 头像尺寸（画布坐标系，像素）
AVATAR_SIZE = 96
AVATAR_RADIUS = 14  # 微信头像小圆角（非完全圆，可配置）
# 实际微信头像为方形圆角，这里默认用方形圆角；如需圆形可设 radius=size/2

# 气泡默认样式
DEFAULT_BUBBLE_RADIUS = 12
DEFAULT_BUBBLE_PADDING = 18   # 内边距
DEFAULT_FONT_SIZE = 32        # 画布坐标字体（约对应 1080 宽）
DEFAULT_LINE_HEIGHT = 1.35
DEFAULT_FONT_WEIGHT = 400     # QFont.Normal

# 气泡与头像间距、消息间距
BUBBLE_AVATAR_GAP = 16
MESSAGE_GAP = 22
GROUP_NICKNAME_GAP = 8

# 顶部栏高度
HEADER_HEIGHT = 128
HEADER_BACK_ICON = 56
HEADER_TITLE_FONT = 44

# 朋友圈
MOMENT_AVATAR_SIZE = 100
MOMENT_CONTENT_FONT = 34
MOMENT_TIME_FONT = 26

# 消息类型枚举
MSG_TEXT = "text"
MSG_VOICE = "voice"
MSG_TIMESTAMP = "timestamp"
MSG_SYSTEM = "system"
MSG_IMAGE = "image"            # 图片消息（P1）
MSG_TRANSFER = "transfer"      # 转账消息（P1）

# 图片消息默认尺寸（基准 1080 宽，画布坐标系）
MSG_IMAGE_MAX_W = 520          # 图片消息最大宽度
MSG_IMAGE_MIN_W = 200          # 图片消息最小宽度
MSG_IMAGE_RADIUS = 12           # 图片消息圆角

# 转账消息样式（基准 1080 宽）
TRANSFER_CARD_W = 360          # 转账卡片宽度
TRANSFER_CARD_H = 150          # 转账卡片高度
TRANSFER_AMOUNT_FONT = 44      # 金额字号
TRANSFER_NOTE_FONT = 24        # 说明字号

# 朋友圈配图尺寸（基准 1080 宽）
MOMENT_IMAGE_SIZE = 320        # 单张配图展示尺寸（适度放大）

# 会话类型
CHAT_SINGLE = "single"
CHAT_GROUP = "group"

# 背景类型
BG_SOLID = "solid"
BG_IMAGE = "image"

# 背景显示方式
BG_STRETCH = "stretch"
BG_TILE = "tile"
BG_CENTER = "center"
BG_BLUR = "blur"

# 主题
THEME_LIGHT = "light"
THEME_DARK = "dark"
THEME_SYSTEM = "system"

# 最大限制
MAX_NICKNAME_LEN = 32
MAX_AVATAR_MB = 10
MAX_BG_MB = 20
MAX_VOICE_SECONDS = 60
MIN_VOICE_SECONDS = 1
UNDO_LIMIT = 80  # 撤销步数上限

# 自动保存间隔（毫秒）
AUTOSAVE_INTERVAL_MS = 30000

# 默认导出目录名
DEFAULT_EXPORT_SUBDIR = "聊天截图模拟器/导出"


def qcolor(hex_str: str) -> QColor:
    """安全的颜色转换，支持 #RGB / #RRGGBB / #RRGGBBAA"""
    if not hex_str:
        return QColor("#000000")
    s = hex_str.strip()
    if not s.startswith("#"):
        s = "#" + s
    c = QColor(s)
    if not c.isValid():
        return QColor("#000000")
    return c


def resolution_size(key: str) -> QSizeF:
    w, h = RESOLUTIONS.get(key, (1080, 2376))
    return QSizeF(w, h)
