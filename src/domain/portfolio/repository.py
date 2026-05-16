from abc import ABC, abstractmethod
from typing import Optional
from src.domain.portfolio.entities import Portfolio
from src.domain.portfolio.value_objects import Holding


class IPortfolioRepository(ABC):

    @abstractmethod
    def get(self, account_id: str, user_id: int) -> Optional[Portfolio]:
        pass

    @abstractmethod
    def list_by_user(self, user_id: int) -> list[Portfolio]:
        pass

    @abstractmethod
    def create(self, user_id: int, account_id: str, account_name: str, available_funds: float) -> Portfolio:
        pass

    @abstractmethod
    def update_funds(self, account_id: str, available_funds: float) -> None:
        pass

    @abstractmethod
    def upsert_holding(self, account_id: str, holding: Holding) -> None:
        pass

    @abstractmethod
    def delete_holding(self, account_id: str, stock_code: str) -> bool:
        pass

    @abstractmethod
    def delete(self, account_id: str, user_id: int) -> bool:
        pass
