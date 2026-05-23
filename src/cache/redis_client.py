import logging
import redis

logger = logging.getLogger(__name__)
_client = None


def init_redis(config: dict):
    global _client
    try:
        _client = redis.Redis(**config)
        _client.ping()
        logger.info("Redis 连接成功")
    except Exception as e:
        logger.warning(f"Redis 连接失败，缓存功能将被跳过: {e}")
        _client = None


def get_redis():
    return _client
