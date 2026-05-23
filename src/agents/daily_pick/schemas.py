from typing import Annotated, List, TypedDict
import operator


class StockCandidate(TypedDict):
    code: str
    name: str
    source: str   # "news" | "tech" | "blogger"
    signal: str   # 原始信号文本，供 synthesizer 参考


class FinalPick(TypedDict):
    code: str
    name: str
    reason: str   # ≤15字，如"光伏政策催化+量能放大"


class DailyPickState(TypedDict):
    date: str
    # 三路并行写入，operator.add 自动合并列表
    candidates: Annotated[List[StockCandidate], operator.add]
    final_picks: List[FinalPick]
