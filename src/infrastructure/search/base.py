from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str
    source: str = ""


@dataclass(frozen=True)
class SearchResponse:
    query: str
    results: list[SearchResult] = field(default_factory=list)
    raw_text: str = ""      # 部分实现只返回纯文本（如 DuckDuckGo）

    def to_text(self) -> str:
        if self.raw_text:
            return self.raw_text
        if not self.results:
            return f"未找到关于「{self.query}」的相关信息。"
        lines = [f"关于「{self.query}」的搜索结果：\n"]
        for i, r in enumerate(self.results, 1):
            lines.append(f"{i}. {r.title}")
            if r.url:
                lines.append(f"   来源: {r.url}")
            lines.append(f"   {r.snippet}\n")
        return "\n".join(lines)


class ISearchClient(ABC):
    """搜索客户端抽象接口，供任何 agent / 工具调用"""

    @abstractmethod
    def search(self, query: str, max_results: int = 5) -> SearchResponse:
        """执行搜索，返回 SearchResponse"""

    def search_text(self, query: str, max_results: int = 5) -> str:
        """便捷方法：直接返回格式化文本"""
        return self.search(query, max_results).to_text()
