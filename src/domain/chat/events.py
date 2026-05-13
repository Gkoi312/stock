from dataclasses import dataclass


@dataclass
class TurnAdded:
    """每成功完成一轮对话后触发"""
    session_id: str
    turn_count: int


@dataclass
class HistoryCompressed:
    """触发摘要压缩后触发"""
    session_id: str
    old_message_count: int
    new_message_count: int
    summary_length: int
