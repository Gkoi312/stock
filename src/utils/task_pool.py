import logging
from concurrent.futures import ThreadPoolExecutor, Future

logger = logging.getLogger(__name__)


class AppTaskPool:
    """
    通用双池线程池：
      io_pool  — 网络请求、数据库读写等 IO 密集任务
      ai_pool  — LLM 调用等受 API 限流的任务
    submit() 返回 Future，调用方可选择等待或忽略。
    """

    def __init__(self, io_workers: int = 4, ai_workers: int = 2):
        self._pools = {
            "io": ThreadPoolExecutor(max_workers=io_workers, thread_name_prefix="io"),
            "ai": ThreadPoolExecutor(max_workers=ai_workers, thread_name_prefix="ai"),
        }

    def submit(self, pool: str, fn, *args, name: str = None, retries: int = 0, **kwargs) -> Future:
        executor = self._pools.get(pool, self._pools["io"])
        task_name = name or fn.__name__
        return executor.submit(self._run, fn, args, kwargs, task_name, retries)

    def _run(self, fn, args, kwargs, name, retries):
        for attempt in range(retries + 1):
            try:
                return fn(*args, **kwargs)
            except Exception as e:
                if attempt == retries:
                    logger.error(f"任务[{name}] 最终失败: {e}")
                    raise
                logger.warning(f"任务[{name}] 第{attempt + 1}次失败，重试: {e}")

    def shutdown(self, wait: bool = True):
        for pool in self._pools.values():
            pool.shutdown(wait=wait)
