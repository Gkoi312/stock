import logging
import os
from pathlib import Path

from nemoguardrails import RailsConfig, LLMRails

logger = logging.getLogger(__name__)

_rails: LLMRails | None = None

_CONFIG_DIR = Path(__file__).parent / "config"


def _get_rails() -> LLMRails:
    global _rails
    if _rails is not None:
        return _rails
    try:
        config = RailsConfig.from_path(str(_CONFIG_DIR))
        _rails = LLMRails(config)
        logger.info("NeMo Guardrails 初始化成功")
    except Exception as e:
        logger.error(f"NeMo Guardrails 初始化失败: {e}")
        _rails = None
    return _rails


def check_input(message: str) -> str | None:
    """
    检查用户输入是否触发 rail。
    返回 None 表示安全，返回字符串表示拒绝理由（直接回复给用户）。
    """
    rails = _get_rails()
    if rails is None:
        return None

    try:
        import asyncio
        response = asyncio.run(
            rails.generate_async(messages=[{"role": "user", "content": message}])
        )
        # NeMo 拦截时会返回预设的拒绝语，而不是调用 LLM
        # 判断：如果返回的是我们预设的拒绝语之一，说明被拦截
        blocked_prefixes = ("抱歉，我只能", "检测到异常指令", "为保障系统稳定")
        content = response.get("content", "")
        if any(content.startswith(p) for p in blocked_prefixes):
            return content
        return None
    except Exception as e:
        logger.warning(f"Guardrails 检测异常，跳过: {e}")
        return None
