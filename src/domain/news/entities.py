from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class NewsItem:
    source: str
    title: str
    content: Optional[str] = None
    pub_time: Optional[datetime] = None
    is_hot: bool = False
    id: Optional[int] = None
    created_at: Optional[datetime] = None
