import os
import logging

from src.infrastructure.search.base import ISearchClient

logger = logging.getLogger(__name__)

_instance: ISearchClient | None = None


def get_search_client() -> ISearchClient:
    """
    全局单例工厂。
    默认使用 AKShare 财联社，设置 TAVILY_API_KEY 后切换为 Tavily。
    """
    global _instance
    if _instance is not None:
        return _instance

    if os.getenv("TAVILY_API_KEY"):
        try:
            from src.infrastructure.search.tavily import TavilySearchClient
            _instance = TavilySearchClient()
            logger.info("搜索客户端: Tavily")
            return _instance
        except ImportError:
            logger.warning("TAVILY_API_KEY 已配置但 tavily-python 未安装，降级到 AKShare 财联社")

    from src.infrastructure.search.akshare_cls import AKShareCLSClient
    _instance = AKShareCLSClient()
    logger.info("搜索客户端: AKShare 财联社")
    return _instance


def reset_search_client() -> None:
    """测试用：清除单例缓存"""
    global _instance
    _instance = None
