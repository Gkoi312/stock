from abc import ABC, abstractmethod
from datetime import date
from typing import List

from src.domain.daily_pick.entities import DailyPick


class IDailyPickRepository(ABC):

    @abstractmethod
    def get_by_date(self, pick_date: date) -> List[DailyPick]:
        pass

    @abstractmethod
    def get_recent(self, days: int) -> List[DailyPick]:
        pass

    @abstractmethod
    def save_picks(self, pick_date: date, picks: List[DailyPick]) -> None:
        pass
