# -*- coding: utf-8 -*-
"""数据模型：角色、会话、消息、朋友圈、项目。

所有模型支持 to_dict / from_dict 以便保存/加载项目文件（JSON）。
模型间通过 id 引用，便于撤销/重做与序列化。
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from . import constants as C


def new_id() -> str:
    return uuid.uuid4().hex


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class BubbleStyle:
    """气泡样式：可作用于消息或角色默认样式"""
    bubbleColor: str = ""
    fontColor: str = ""
    borderRadius: int = C.DEFAULT_BUBBLE_RADIUS
    padding: int = C.DEFAULT_BUBBLE_PADDING
    fontSize: int = C.DEFAULT_FONT_SIZE
    lineHeight: float = C.DEFAULT_LINE_HEIGHT
    fontWeight: int = C.DEFAULT_FONT_WEIGHT

    def to_dict(self) -> dict:
        return self.__dict__.copy()

    @classmethod
    def from_dict(cls, d: dict) -> "BubbleStyle":
        return cls(
            bubbleColor=d.get("bubbleColor", ""),
            fontColor=d.get("fontColor", ""),
            borderRadius=d.get("borderRadius", C.DEFAULT_BUBBLE_RADIUS),
            padding=d.get("padding", C.DEFAULT_BUBBLE_PADDING),
            fontSize=d.get("fontSize", C.DEFAULT_FONT_SIZE),
            lineHeight=d.get("lineHeight", C.DEFAULT_LINE_HEIGHT),
            fontWeight=d.get("fontWeight", C.DEFAULT_FONT_WEIGHT),
        )


@dataclass
class Background:
    type: str = C.BG_SOLID           # solid / image
    color: str = C.DEFAULT_COLORS["chat_bg"]
    imagePath: str = ""
    displayMode: str = C.BG_STRETCH  # stretch/tile/center/blur
    brightness: int = 100            # 0-100，100 为原图

    def to_dict(self) -> dict:
        return self.__dict__.copy()

    @classmethod
    def from_dict(cls, d: dict) -> "Background":
        return cls(
            type=d.get("type", C.BG_SOLID),
            color=d.get("color", C.DEFAULT_COLORS["chat_bg"]),
            imagePath=d.get("imagePath", ""),
            displayMode=d.get("displayMode", C.BG_STRETCH),
            brightness=d.get("brightness", 100),
        )


@dataclass
class Character:
    id: str = field(default_factory=new_id)
    name: str = "新角色"
    avatar: str = ""                 # 头像图片路径；为空则生成默认头像
    defaultBubbleColor: str = C.DEFAULT_COLORS["left_bubble"]
    defaultFontColor: str = C.DEFAULT_COLORS["left_font"]
    createdAt: str = field(default_factory=_now_iso)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "avatar": self.avatar,
            "defaultBubbleColor": self.defaultBubbleColor,
            "defaultFontColor": self.defaultFontColor,
            "createdAt": self.createdAt,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Character":
        return cls(
            id=d.get("id", new_id()),
            name=d.get("name", "新角色"),
            avatar=d.get("avatar", ""),
            defaultBubbleColor=d.get("defaultBubbleColor", C.DEFAULT_COLORS["left_bubble"]),
            defaultFontColor=d.get("defaultFontColor", C.DEFAULT_COLORS["left_font"]),
            createdAt=d.get("createdAt", _now_iso()),
        )


@dataclass
class Message:
    id: str = field(default_factory=new_id)
    type: str = C.MSG_TEXT           # text/voice/timestamp/system/image/transfer
    senderId: str = ""               # 角色 id；时间戳/系统提示可为空
    side: str = "left"               # left/right
    content: str = ""                # 文本内容
    bubbleStyle: BubbleStyle = field(default_factory=BubbleStyle)
    voiceDuration: int = 0           # 语音时长（秒）
    voiceText: str = ""              # 语音转文字
    showVoiceText: bool = False
    showUnreadDot: bool = False
    # 群聊中是否显示昵称/头像
    showNickname: bool = True
    showAvatar: bool = True
    # 图片消息
    imagePath: str = ""              # 图片路径
    # 转账消息
    transferAmount: str = ""         # 转账金额（文本，如 "0.01"）
    transferNote: str = ""           # 转账说明
    transferPayee: str = ""          # 收款方昵称（可选，留空则用"对方/我"）

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type,
            "senderId": self.senderId,
            "side": self.side,
            "content": self.content,
            "bubbleStyle": self.bubbleStyle.to_dict(),
            "voiceDuration": self.voiceDuration,
            "voiceText": self.voiceText,
            "showVoiceText": self.showVoiceText,
            "showUnreadDot": self.showUnreadDot,
            "showNickname": self.showNickname,
            "showAvatar": self.showAvatar,
            "imagePath": self.imagePath,
            "transferAmount": self.transferAmount,
            "transferNote": self.transferNote,
            "transferPayee": self.transferPayee,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Message":
        return cls(
            id=d.get("id", new_id()),
            type=d.get("type", C.MSG_TEXT),
            senderId=d.get("senderId", ""),
            side=d.get("side", "left"),
            content=d.get("content", ""),
            bubbleStyle=BubbleStyle.from_dict(d.get("bubbleStyle", {})),
            voiceDuration=d.get("voiceDuration", 0),
            voiceText=d.get("voiceText", ""),
            showVoiceText=d.get("showVoiceText", False),
            showUnreadDot=d.get("showUnreadDot", False),
            showNickname=d.get("showNickname", True),
            showAvatar=d.get("showAvatar", True),
            imagePath=d.get("imagePath", ""),
            transferAmount=d.get("transferAmount", ""),
            transferNote=d.get("transferNote", ""),
            transferPayee=d.get("transferPayee", ""),
        )


@dataclass
class Conversation:
    id: str = field(default_factory=new_id)
    type: str = C.CHAT_SINGLE         # single/group
    title: str = "新会话"
    background: Background = field(default_factory=Background)
    participantIds: list[str] = field(default_factory=list)
    messages: list[Message] = field(default_factory=list)
    leftBubbleColor: str = C.DEFAULT_COLORS["left_bubble"]
    leftFontColor: str = C.DEFAULT_COLORS["left_font"]
    rightBubbleColor: str = C.DEFAULT_COLORS["right_bubble"]
    rightFontColor: str = C.DEFAULT_COLORS["right_font"]
    # 单聊：左右角色 id
    leftId: str = ""
    rightId: str = ""
    # 群聊
    groupMemberCount: int = 0          # 标题显示人数，0 表示用实际成员数
    rightShowAvatar: bool = False      # 群聊中我的消息是否显示头像/昵称

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type,
            "title": self.title,
            "background": self.background.to_dict(),
            "participantIds": list(self.participantIds),
            "messages": [m.to_dict() for m in self.messages],
            "leftBubbleColor": self.leftBubbleColor,
            "leftFontColor": self.leftFontColor,
            "rightBubbleColor": self.rightBubbleColor,
            "rightFontColor": self.rightFontColor,
            "leftId": self.leftId,
            "rightId": self.rightId,
            "groupMemberCount": self.groupMemberCount,
            "rightShowAvatar": self.rightShowAvatar,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Conversation":
        return cls(
            id=d.get("id", new_id()),
            type=d.get("type", C.CHAT_SINGLE),
            title=d.get("title", "新会话"),
            background=Background.from_dict(d.get("background", {})),
            participantIds=list(d.get("participantIds", [])),
            messages=[Message.from_dict(m) for m in d.get("messages", [])],
            leftBubbleColor=d.get("leftBubbleColor", C.DEFAULT_COLORS["left_bubble"]),
            leftFontColor=d.get("leftFontColor", C.DEFAULT_COLORS["left_font"]),
            rightBubbleColor=d.get("rightBubbleColor", C.DEFAULT_COLORS["right_bubble"]),
            rightFontColor=d.get("rightFontColor", C.DEFAULT_COLORS["right_font"]),
            leftId=d.get("leftId", ""),
            rightId=d.get("rightId", ""),
            groupMemberCount=d.get("groupMemberCount", 0),
            rightShowAvatar=d.get("rightShowAvatar", False),
        )


@dataclass
class Comment:
    nickname: str = ""
    content: str = ""

    def to_dict(self) -> dict:
        return {"nickname": self.nickname, "content": self.content}

    @classmethod
    def from_dict(cls, d: dict) -> "Comment":
        return cls(nickname=d.get("nickname", ""), content=d.get("content", ""))


@dataclass
class MomentPost:
    id: str = field(default_factory=new_id)
    authorId: str = ""
    authorName: str = ""              # 临时作者昵称（无角色时）
    content: str = ""
    images: list[str] = field(default_factory=list)   # P1
    likes: list[str] = field(default_factory=list)    # 昵称列表
    comments: list[Comment] = field(default_factory=list)
    timeText: str = "刚刚"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "authorId": self.authorId,
            "authorName": self.authorName,
            "content": self.content,
            "images": list(self.images),
            "likes": list(self.likes),
            "comments": [c.to_dict() for c in self.comments],
            "timeText": self.timeText,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "MomentPost":
        return cls(
            id=d.get("id", new_id()),
            authorId=d.get("authorId", ""),
            authorName=d.get("authorName", ""),
            content=d.get("content", ""),
            images=list(d.get("images", [])),
            likes=list(d.get("likes", [])),
            comments=[Comment.from_dict(c) for c in d.get("comments", [])],
            timeText=d.get("timeText", "刚刚"),
        )


@dataclass
class ProjectSettings:
    resolution: str = C.DEFAULT_RESOLUTION_KEY
    theme: str = C.THEME_LIGHT
    # 全局默认背景
    defaultBackground: Background = field(default_factory=Background)
    showWatermark: bool = False

    def to_dict(self) -> dict:
        return {
            "resolution": self.resolution,
            "theme": self.theme,
            "defaultBackground": self.defaultBackground.to_dict(),
            "showWatermark": self.showWatermark,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ProjectSettings":
        return cls(
            resolution=d.get("resolution", C.DEFAULT_RESOLUTION_KEY),
            theme=d.get("theme", C.THEME_LIGHT),
            defaultBackground=Background.from_dict(d.get("defaultBackground", {})),
            showWatermark=d.get("showWatermark", False),
        )


@dataclass
class Project:
    id: str = field(default_factory=new_id)
    name: str = "未命名项目"
    characters: list[Character] = field(default_factory=list)
    conversations: list[Conversation] = field(default_factory=list)
    moments: list[MomentPost] = field(default_factory=list)
    settings: ProjectSettings = field(default_factory=ProjectSettings)
    filePath: str = ""                # 关联的项目文件路径（不序列化）
    createdAt: str = field(default_factory=_now_iso)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "characters": [c.to_dict() for c in self.characters],
            "conversations": [cv.to_dict() for cv in self.conversations],
            "moments": [m.to_dict() for m in self.moments],
            "settings": self.settings.to_dict(),
            "createdAt": self.createdAt,
            "appVersion": C.APP_VERSION,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        p = cls(
            id=d.get("id", new_id()),
            name=d.get("name", "未命名项目"),
            characters=[Character.from_dict(c) for c in d.get("characters", [])],
            conversations=[Conversation.from_dict(cv) for cv in d.get("conversations", [])],
            moments=[MomentPost.from_dict(m) for m in d.get("moments", [])],
            settings=ProjectSettings.from_dict(d.get("settings", {})),
            createdAt=d.get("createdAt", _now_iso()),
        )
        return p

    # ---- 便捷查询 ----
    def get_character(self, cid: str) -> Character | None:
        for c in self.characters:
            if c.id == cid:
                return c
        return None

    def get_conversation(self, cid: str) -> Conversation | None:
        for cv in self.conversations:
            if cv.id == cid:
                return cv
        return None

    def to_json(self) -> str:
        """序列化为 JSON 字符串（用于撤销/重做快照与自动保存）。"""
        return json.dumps(self.to_dict(), ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def from_json(cls, text: str) -> "Project":
        return cls.from_dict(json.loads(text))

    def save_to_file(self, path: str):
        """保存项目到 .wcp 项目文件（JSON）。"""
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)

    @classmethod
    def load_from_file(cls, path: str) -> "Project":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        p = cls.from_dict(data)
        p.filePath = path
        return p
