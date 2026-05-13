import logging
import os

from src.infrastructure.search.base import ISearchClient, SearchResponse, SearchResult

logger = logging.getLogger(__name__)


class TavilySearchClient(ISearchClient):
    """
    基于 Tavily API 的搜索实现，结果质量更高，支持结构化结果。
    需要安装: pip install tavily-python
    需要配置: 环境变量 TAVILY_API_KEY
    """

    def __init__(self, api_key: str | None = None):
        try:
            from tavily import TavilyClient
            self._client = TavilyClient(api_key=api_key or os.getenv("TAVILY_API_KEY"))
        except ImportError:
            raise ImportError("请先安装 tavily-python: pip install tavily-python")

    def search(self, query: str, max_results: int = 5) -> SearchResponse:
        try:
            resp = self._client.search(
                query=query,
                max_results=max_results,
                search_depth="advanced",
            )
            results = [
                SearchResult(
                    title=r.get("title", ""),
                    url=r.get("url", ""),
                    snippet=r.get("content", ""),
                    source=r.get("source", ""),
                )
                for r in resp.get("results", [])
            ]
            return SearchResponse(query=query, results=results)
        except Exception as e:
            logger.error(f"Tavily search 失败: {e}")
            return SearchResponse(query=query, raw_text=f"搜索失败: {e}")
