import uuid
from datetime import date
from typing import Optional

from src.domain.portfolio.entities import Portfolio
from src.domain.portfolio.repository import IPortfolioRepository
from src.domain.portfolio.value_objects import Holding
from src.infrastructure.portfolio.mysql_repository import MySQLPortfolioRepository


class PortfolioApplication:

    def __init__(self, repo: IPortfolioRepository):
        self._repo = repo

    def get(self, account_id: str, user_id: int) -> Optional[Portfolio]:
        return self._repo.get(account_id, user_id)

    def list_by_user(self, user_id: int) -> list[dict]:
        portfolios = self._repo.list_by_user(user_id)
        return [self._to_dict(p) for p in portfolios]

    def create(self, user_id: int, account_name: str, available_funds: float) -> dict:
        account_id = str(uuid.uuid4())[:16].replace("-", "")
        p = self._repo.create(user_id, account_id, account_name, available_funds)
        return self._to_dict(p)

    def update_funds(self, account_id: str, user_id: int, available_funds: float) -> bool:
        p = self._repo.get(account_id, user_id)
        if not p:
            return False
        self._repo.update_funds(account_id, available_funds)
        return True

    def upsert_holding(
        self,
        account_id: str,
        user_id: int,
        stock_code: str,
        stock_name: str,
        cost_price: float,
        quantity: int,
        purchase_date: date,
    ) -> bool:
        p = self._repo.get(account_id, user_id)
        if not p:
            return False
        holding = Holding(
            stock_code=stock_code,
            stock_name=stock_name,
            cost_price=cost_price,
            quantity=quantity,
            purchase_date=purchase_date,
        )
        self._repo.upsert_holding(account_id, holding)
        return True

    def delete_holding(self, account_id: str, user_id: int, stock_code: str) -> bool:
        p = self._repo.get(account_id, user_id)
        if not p:
            return False
        return self._repo.delete_holding(account_id, stock_code)

    def delete(self, account_id: str, user_id: int) -> bool:
        return self._repo.delete(account_id, user_id)

    @staticmethod
    def _to_dict(p: Portfolio) -> dict:
        return {
            "account_id": p.account_id,
            "account_name": p.account_name,
            "available_funds": p.available_funds,
            "holdings": [
                {
                    "stock_code": h.stock_code,
                    "stock_name": h.stock_name,
                    "cost_price": h.cost_price,
                    "quantity": h.quantity,
                    "purchase_date": h.purchase_date.isoformat(),
                    "is_tradable": h.is_tradable,
                }
                for h in p.holdings
            ],
        }


portfolio_app = PortfolioApplication(repo=MySQLPortfolioRepository())
