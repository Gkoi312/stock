import logging
from datetime import date
from typing import Optional

from src.db.engine import get_db_session
from src.db.models.portfolio import UserPortfolio, PortfolioHolding
from src.domain.portfolio.entities import Portfolio
from src.domain.portfolio.repository import IPortfolioRepository
from src.domain.portfolio.value_objects import Holding

logger = logging.getLogger(__name__)


class MySQLPortfolioRepository(IPortfolioRepository):

    def get(self, account_id: str, user_id: int) -> Optional[Portfolio]:
        try:
            with get_db_session() as db:
                orm = db.query(UserPortfolio).filter_by(account_id=account_id, user_id=user_id).first()
                if not orm:
                    return None
                holdings = self._load_holdings(db, account_id)
                return self._to_entity(orm, holdings)
        except Exception as e:
            logger.error(f"get portfolio 失败: {e}")
            return None

    def list_by_user(self, user_id: int) -> list[Portfolio]:
        try:
            with get_db_session() as db:
                rows = db.query(UserPortfolio).filter_by(user_id=user_id).all()
                result = []
                for orm in rows:
                    holdings = self._load_holdings(db, orm.account_id)
                    result.append(self._to_entity(orm, holdings))
                return result
        except Exception as e:
            logger.error(f"list_by_user 失败: {e}")
            return []

    def create(self, user_id: int, account_id: str, account_name: str, available_funds: float) -> Portfolio:
        try:
            with get_db_session() as db:
                orm = UserPortfolio(
                    user_id=user_id,
                    account_id=account_id,
                    account_name=account_name,
                    available_funds=available_funds,
                )
                db.add(orm)
                db.flush()
        except Exception as e:
            logger.error(f"create portfolio 失败: {e}")
        return Portfolio(
            account_id=account_id,
            user_id=user_id,
            account_name=account_name,
            available_funds=available_funds,
        )

    def update_funds(self, account_id: str, available_funds: float) -> None:
        try:
            with get_db_session() as db:
                db.query(UserPortfolio).filter_by(account_id=account_id).update(
                    {"available_funds": available_funds}
                )
        except Exception as e:
            logger.error(f"update_funds 失败: {e}")

    def upsert_holding(self, account_id: str, holding: Holding) -> None:
        try:
            with get_db_session() as db:
                existing = db.query(PortfolioHolding).filter_by(
                    account_id=account_id, stock_code=holding.stock_code
                ).first()
                if existing:
                    existing.stock_name = holding.stock_name
                    existing.cost_price = holding.cost_price
                    existing.quantity = holding.quantity
                    existing.purchase_date = holding.purchase_date
                else:
                    db.add(PortfolioHolding(
                        account_id=account_id,
                        stock_code=holding.stock_code,
                        stock_name=holding.stock_name,
                        cost_price=holding.cost_price,
                        quantity=holding.quantity,
                        purchase_date=holding.purchase_date,
                    ))
        except Exception as e:
            logger.error(f"upsert_holding 失败: {e}")

    def delete_holding(self, account_id: str, stock_code: str) -> bool:
        try:
            with get_db_session() as db:
                deleted = db.query(PortfolioHolding).filter_by(
                    account_id=account_id, stock_code=stock_code
                ).delete()
                return deleted > 0
        except Exception as e:
            logger.error(f"delete_holding 失败: {e}")
            return False

    def delete(self, account_id: str, user_id: int) -> bool:
        try:
            with get_db_session() as db:
                db.query(PortfolioHolding).filter_by(account_id=account_id).delete()
                deleted = db.query(UserPortfolio).filter_by(
                    account_id=account_id, user_id=user_id
                ).delete()
                return deleted > 0
        except Exception as e:
            logger.error(f"delete portfolio 失败: {e}")
            return False

    def _load_holdings(self, db, account_id: str) -> list[Holding]:
        rows = db.query(PortfolioHolding).filter_by(account_id=account_id).all()
        return [
            Holding(
                stock_code=r.stock_code,
                stock_name=r.stock_name,
                cost_price=float(r.cost_price),
                quantity=r.quantity,
                purchase_date=r.purchase_date if isinstance(r.purchase_date, date) else r.purchase_date,
            )
            for r in rows
        ]

    @staticmethod
    def _to_entity(orm: UserPortfolio, holdings: list[Holding]) -> Portfolio:
        return Portfolio(
            account_id=orm.account_id,
            user_id=orm.user_id,
            account_name=orm.account_name or "",
            available_funds=float(orm.available_funds),
            holdings=holdings,
        )
