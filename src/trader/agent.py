import json
import logging
import os
from datetime import datetime, timedelta

import requests

from src.agents.advisor.advisor import run_research
from src.agents.advisor.schemas import StepResult
from src.agents.advisor.synthesizer import _build_summary
from src.application.portfolio.portfolio_application import portfolio_app
from src.database import MySQLDatabase
from src.trader.config import TRADER_ACCOUNT_ID, TRADER_USER_ID
from src.trader.prompts import TRADE_PLAN_SYSTEM, TRADE_PLAN_USER
from src.trader.schemas import BuyOrder, DailyTradePlan, HoldOrder, SellOrder

logger = logging.getLogger(__name__)

MAX_STEPS = 12  # 传给 run_research，与 advisor 保持一致
_HOLIDAY_API = "https://timor.tech/api/holiday/info/{date}"
_HOLIDAY_HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://timor.tech"}


def run_daily_plan(db: MySQLDatabase) -> DailyTradePlan | None:
    """
    交易员 Agent 主入口：加载持仓 → Plan-Execute-Replan → 生成次日交易计划 → 写入日志文件。
    由 TraderScheduler 在每个工作日 19:00 自动调用。
    """
    from src.agents.agent_config import get_deepseek_v4_llm, get_deepseek_v4_llm_no_thinking

    fast_llm = get_deepseek_v4_llm_no_thinking()
    think_llm = get_deepseek_v4_llm()

    try:
        # ── 1. 加载持仓 ──
        portfolio = portfolio_app.get(TRADER_ACCOUNT_ID, TRADER_USER_ID)
        if not portfolio:
            logger.warning("Trader 账户 %s 不存在，跳过计划生成", TRADER_ACCOUNT_ID)
            return None
        if portfolio.holdings:
            logger.info("持仓加载完成：%d 只股票，可用资金 %.2f",
                        len(portfolio.holdings), portfolio.available_funds)
        else:
            logger.info("账户暂无持仓（刚开户），可用资金 %.2f，将生成纯买入计划",
                        portfolio.available_funds)
            if portfolio.available_funds <= 0:
                logger.warning("账户无持仓且无可用资金，跳过计划生成")
                return None

        # ── 2 & 3. Plan-Execute-Replan（复用 advisor 共享函数）──
        completed = run_research(portfolio, db, fast_llm, MAX_STEPS)
        logger.info("研究完成，共执行 %d 步", len(completed))

        # ── 4. 生成交易计划 ──
        next_date = _next_trade_date()
        plan = _synthesize(portfolio, completed, think_llm, next_date)
        logger.info("明日计划生成完成（%s）: %s", plan.plan_date, plan.summary)

        # ── 5. 写入日志文件 ──
        _save_plan(plan)

        return plan

    except Exception as e:
        logger.error("Trader 日计划生成失败: %s", e, exc_info=True)
        return None


# ─────────────────────────────────────────────────────────
# 内部函数
# ─────────────────────────────────────────────────────────

def _synthesize(portfolio, completed: list[StepResult], llm, next_date: str) -> DailyTradePlan:
    from langchain_core.messages import HumanMessage, SystemMessage

    messages = [
        SystemMessage(content=TRADE_PLAN_SYSTEM),
        HumanMessage(content=TRADE_PLAN_USER.format(
            portfolio_context=portfolio.to_context_text(),
            research_summary=_build_summary(completed),
            next_trade_date=next_date,
        )),
    ]

    response = llm.invoke(messages)
    raw = response.content.strip()
    # 去掉偶发的 markdown 代码块
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]

    data = json.loads(raw.strip())
    return DailyTradePlan(
        plan_date=next_date,
        account_id=portfolio.account_id,
        sell_orders=[SellOrder(**o) for o in data.get("sell_orders", [])],
        buy_orders=[BuyOrder(**o) for o in data.get("buy_orders", [])],
        hold_orders=[HoldOrder(**o) for o in data.get("hold_orders", [])],
        estimated_cash_after=float(data.get("estimated_cash_after", 0)),
        summary=data.get("summary", ""),
    )


def _next_trade_date() -> str:
    """返回下一个 A 股交易日，跳过周末和节假日（调 timor.tech API）。"""
    today = datetime.now()
    delta = 1
    while True:
        candidate = today + timedelta(days=delta)
        if _is_trade_day(candidate):
            return candidate.strftime("%Y-%m-%d")
        delta += 1


def _is_trade_day(dt: datetime) -> bool:
    if dt.weekday() >= 5:
        return False
    try:
        url = _HOLIDAY_API.format(date=dt.strftime("%Y-%m-%d"))
        resp = requests.get(url, headers=_HOLIDAY_HEADERS, timeout=5)
        resp.raise_for_status()
        holiday_info = resp.json().get("holiday")
        if holiday_info is None:
            return True
        return not holiday_info.get("holiday", True)
    except Exception:
        # API 不可达时退化为仅跳过周末
        return True


def _save_plan(plan: DailyTradePlan):
    """将计划写入 trader_plans/YYYY-MM-DD.md，并同时打印到日志。"""
    os.makedirs("trader_plans", exist_ok=True)
    path = f"trader_plans/{plan.plan_date}.md"

    lines = [
        f"# 明日交易计划  {plan.plan_date}",
        f"**账户**：{plan.account_id}",
        f"**生成时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
    ]

    if plan.sell_orders:
        lines.append("## 🔴 卖出")
        for o in plan.sell_orders:
            lines += [
                f"- **{o.stock_name}（{o.stock_code}）**",
                f"  - 数量：{o.quantity} 股",
                f"  - 挂单价：不低于 ¥{o.min_price:.2f}",
                f"  - 预计回款：¥{o.estimated_proceeds:,.0f}",
                f"  - 理由：{o.reason}",
                "",
            ]

    if plan.buy_orders:
        lines.append("## 🟢 买入")
        for o in plan.buy_orders:
            lines += [
                f"- **{o.stock_name}（{o.stock_code}）**",
                f"  - 数量：{o.quantity} 股",
                f"  - 挂单价：不高于 ¥{o.max_price:.2f}",
                f"  - 预计花费：¥{o.estimated_cost:,.0f}",
                f"  - 理由：{o.reason}",
                "",
            ]

    if plan.hold_orders:
        lines.append("## ⏸ 持有")
        for o in plan.hold_orders:
            lines += [
                f"- **{o.stock_name}（{o.stock_code}）**",
                f"  - 止损价：¥{o.stop_loss:.2f}",
                f"  - 理由：{o.reason}",
                "",
            ]

    lines += [
        "---",
        f"**执行后预计现金**：¥{plan.estimated_cash_after:,.0f}",
        f"**计划总结**：{plan.summary}",
    ]

    content = "\n".join(lines)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)

    logger.info("交易计划已写入 %s", path)
    logger.info("\n%s", content)
