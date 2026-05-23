from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional


@dataclass
class DailyPick:
    stock_code: str
    stock_name: str
    reason: str
    pick_date: date
    sources: Optional[str] = None
    id: Optional[int] = None
    created_at: Optional[datetime] = None
