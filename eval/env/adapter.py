"""
评测环境适配器 — 将 fixture 数据注入 Agent 的数据层，隔离真实 DB / 外部 API。
"""

from contextlib import ContextDecorator
from typing import Any, Dict, List
from unittest.mock import patch


class EvalEnvAdapter(ContextDecorator):
    """在 with 块内用 fixture 替换 MySQL 查询和新闻 API。"""

    def __init__(self, fixture: Dict[str, Any]):
        self.fixture = fixture
        self._patches: List[Any] = []

    def _mock_get_recent_analysis(self, stock_code=None, limit=10):
        records = self.fixture.get("recent_analysis", [])
        return records[:limit] if limit else records

    def _mock_get_stock_indicators_history_list(self, stock_code, days=365):
        return self.fixture.get("history_records", [])

    def _mock_get_sectors_by_stock(self, stock_code):
        target = self.fixture.get("target_code", "")
        if isinstance(target, list):
            return target
        if target:
            return [{"sector_code": target, "sector_name": target, "is_core_member": 1}]
        return []

    def _mock_get_realtime_stock_news(self, *args, **kwargs):
        return self.fixture.get("realtime_news", "")

    def _mock_score_news_lines(self, raw_text):
        scored = self.fixture.get("scored_news", [])
        if scored:
            return scored
        if not raw_text:
            return []
        return [
            {"title": line.strip(), "label": "neutral", "value": 0.0}
            for line in raw_text.splitlines()
            if len(line.strip()) > 10
        ]

    def _mock_get_mcp_tools(self):
        return []

    def __enter__(self):
        db = "src.database.MySQLDatabase"
        news = "src.agents.nodes.news_collector"
        self._patches = [
            patch(f"{db}.get_recent_analysis", side_effect=self._mock_get_recent_analysis),
            patch(
                f"{db}.get_stock_indicators_history_list",
                side_effect=self._mock_get_stock_indicators_history_list,
            ),
            patch(f"{db}.get_sectors_by_stock", side_effect=self._mock_get_sectors_by_stock),
            patch(f"{news}.get_realtime_stock_news", side_effect=self._mock_get_realtime_stock_news),
            patch(
                "src.agents.dataflows.news.realtime_news.get_realtime_stock_news",
                side_effect=self._mock_get_realtime_stock_news,
            ),
            patch(
                "src.infrastructure.mcp.client.get_mcp_tools",
                side_effect=self._mock_get_mcp_tools,
            ),
            patch(f"{news}._score_news_lines", side_effect=self._mock_score_news_lines),
        ]
        for p in self._patches:
            p.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        for p in reversed(self._patches):
            p.stop()
        return False
