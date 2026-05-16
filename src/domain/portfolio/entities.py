from dataclasses import dataclass, field
from src.domain.portfolio.value_objects import Holding


@dataclass
class Portfolio:
    account_id: str
    user_id: int
    account_name: str
    available_funds: float
    holdings: list[Holding] = field(default_factory=list)

    @property
    def tradable_holdings(self) -> list[Holding]:
        return [h for h in self.holdings if h.is_tradable]

    @property
    def non_tradable_holdings(self) -> list[Holding]:
        return [h for h in self.holdings if not h.is_tradable]

    def to_context_text(self) -> str:
        """生成给 LLM 的持仓描述文本"""
        lines = [
            f"账户：{self.account_name}（{self.account_id}）",
            f"可用资金：{self.available_funds:,.2f} 元",
            "",
            "持仓明细：",
        ]
        for h in self.holdings:
            tradable = "✅可交易" if h.is_tradable else "⛔T+1限制（今日不可卖）"
            lines.append(
                f"  {h.stock_name}（{h.stock_code}）"
                f" × {h.quantity}股，成本价 {h.cost_price} 元  {tradable}"
            )
        if not self.holdings:
            lines.append("  （暂无持仓）")
        return "\n".join(lines)
