from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Holding:
    stock_code: str
    stock_name: str
    cost_price: float
    quantity: int
    purchase_date: date

    @property
    def is_tradable(self) -> bool:
        """A股 T+1：买入日之后才可卖出"""
        return self.purchase_date < date.today()

    @property
    def market_value_hint(self) -> str:
        return f"{self.stock_name}({self.stock_code}) × {self.quantity}股，成本价 {self.cost_price}"
