import logging
import re
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout

from src.infrastructure.search.base import ISearchClient, SearchResponse, SearchResult

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="akshare")


def _call_with_timeout(fn, timeout: int = 15, **kwargs):
    """在独立线程中执行 akshare 调用，超时后抛出 TimeoutError。"""
    future = _executor.submit(fn, **kwargs)
    try:
        return future.result(timeout=timeout)
    except FuturesTimeout:
        future.cancel()
        raise TimeoutError(f"{fn.__name__} 超时（{timeout}s），财联社接口无响应")

_STOCK_CODE_RE = re.compile(r"^\d{6}$")


class AKShareCLSClient(ISearchClient):
    """
    基于 akshare 的财联社搜索实现。
    - 6位股票代码 → ak.stock_news_em，返回个股专属新闻
    - 关键词       → ak.stock_info_global_cls，过滤标题/内容含关键词的电报
    """

    def search(self, query: str, max_results: int = 10) -> SearchResponse:
        query = query.strip()
        try:
            if _STOCK_CODE_RE.match(query):
                return self._search_stock_news(query, max_results)
            return self._search_cls_telegraph(query, max_results)
        except Exception as e:
            logger.error(f"AKShareCLSClient.search 失败: {e}")
            return SearchResponse(query=query, raw_text=f"搜索失败: {e}")

    def _search_stock_news(self, stock_code: str, limit: int) -> SearchResponse:
        if not _STOCK_CODE_RE.match(stock_code):
            return SearchResponse(query=stock_code, raw_text="不合法的请求参数，请使用6位股票代码。")

        import akshare as ak
        df = _call_with_timeout(ak.stock_news_em, timeout=15, symbol=stock_code)
        if df is None or df.empty:
            return SearchResponse(query=stock_code, raw_text=f"未找到股票 {stock_code} 的相关新闻。")

        results = []
        for _, row in df.head(limit).iterrows():
            time_str = str(row.get("发布时间", ""))[:16]
            title = str(row.get("新闻标题", "")).strip()
            content = str(row.get("新闻内容", "")).strip()[:200]
            source = str(row.get("文章来源", ""))
            results.append(SearchResult(
                title=f"[{time_str}] {title}",
                url="",
                snippet=content,
                source=source,
            ))
        return SearchResponse(query=stock_code, results=results)

    def _search_cls_telegraph(self, keyword: str, limit: int) -> SearchResponse:
        import akshare as ak
        df = _call_with_timeout(ak.stock_info_global_cls, timeout=15)
        if df is None or df.empty:
            return SearchResponse(query=keyword, raw_text="财联社电报暂无数据。")

        kw_lower = keyword.lower()
        mask = (
            df["标题"].str.contains(keyword, na=False) |
            df["内容"].str.contains(keyword, na=False)
        )
        if not mask.any():
            return SearchResponse(query=keyword, raw_text=f"财联社近期电报中未找到含「{keyword}」的相关内容。")
        filtered = df[mask]

        results = []
        for _, row in filtered.head(limit).iterrows():
            date = str(row.get("发布日期", ""))
            time_ = str(row.get("发布时间", ""))
            title = str(row.get("标题", "")).strip()
            content = str(row.get("内容", "")).strip()[:200]
            results.append(SearchResult(
                title=f"[{date} {time_}] {title}",
                url="",
                snippet=content,
                source="财联社",
            ))

        if not results:
            return SearchResponse(query=keyword, raw_text=f"财联社电报中未找到含「{keyword}」的相关内容。")
        return SearchResponse(query=keyword, results=results)
