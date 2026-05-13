from dataclasses import dataclass


@dataclass(frozen=True)
class Message:
    """不可变值对象，代表一条对话消息"""
    role: str      # "user" | "assistant"
    content: str
