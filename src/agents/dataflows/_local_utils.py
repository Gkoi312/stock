"""
本地 stub 实现，替代缺失的 tradingagents.utils.* 和 tradingagents.config.* 依赖。
所有导入统一指向此文件，保证 dataflows 模块可以正常加载。
"""
import logging
import re
from datetime import datetime, timedelta
from enum import Enum
from typing import Any


# ============================================================
# 日志 (replaces tradingagents.utils.logging_manager / logging_init)
# ============================================================

def get_logger(name: str = 'agents') -> logging.Logger:
    return logging.getLogger(name)


def setup_dataflow_logging() -> logging.Logger:
    return logging.getLogger('dataflows')


# ============================================================
# Runtime settings (replaces tradingagents.config.runtime_settings)
# ============================================================

def get_timezone_name() -> str:
    return 'Asia/Shanghai'


def get_float(env_key: str, config_key: str = '', default: float = 0.0) -> float:
    """读取 float 配置，优先环境变量，否则返回 default。"""
    import os
    val = os.environ.get(env_key) or os.environ.get(config_key)
    try:
        return float(val) if val is not None else default
    except (ValueError, TypeError):
        return default


def get_int(env_key: str, config_key: str = '', default: int = 0) -> int:
    """读取 int 配置，优先环境变量，否则返回 default。"""
    import os
    val = os.environ.get(env_key) or os.environ.get(config_key)
    try:
        return int(val) if val is not None else default
    except (ValueError, TypeError):
        return default


def use_app_cache_enabled() -> bool:
    return False


# ============================================================
# Database (replaces tradingagents.config.database_manager)
# ============================================================

def get_database_manager():
    return None


def get_mongodb_client():
    return None


def get_mongodb_cache_adapter():
    return None


# ============================================================
# Config (replaces tradingagents.config.config_manager / providers_config)
# ============================================================

class _ConfigManager:
    def get(self, key: str, default: Any = None) -> Any:
        return default

    def __getitem__(self, key: str) -> Any:
        return None

    def __contains__(self, key: str) -> bool:
        return False

    def get_data_dir(self) -> str:
        import os
        return os.path.join(os.path.dirname(__file__), 'data')

    def load_settings(self) -> dict:
        return {}

    def save_settings(self, config: dict) -> None:
        pass

    def __getattr__(self, name: str) -> Any:
        """返回一个通用 callable，避免 AttributeError。"""
        def _stub(*args, **kwargs):
            return None
        return _stub


config_manager = _ConfigManager()


class ConfigManager:
    def __init__(self, config=None):
        self._config = config or {}

    def get(self, key: str, default: Any = None) -> Any:
        return self._config.get(key, default)


def get_provider_config(name: str) -> dict:
    return {}


# ============================================================
# Constants (replaces tradingagents.constants)
# ============================================================

class DataSourceCode(str, Enum):
    TUSHARE = 'tushare'
    BAOSTOCK = 'baostock'
    AKSHARE = 'akshare'
    YFINANCE = 'yfinance'
    FINNHUB = 'finnhub'
    ALPHA_VANTAGE = 'alpha_vantage'
    OPENAI = 'openai'
    MONGODB = 'mongodb'
    REDIS = 'redis'
    FILE = 'file'


# ============================================================
# Stock utils (replaces tradingagents.utils.stock_utils)
# ============================================================

class StockMarket(str, Enum):
    CHINA = 'china'
    HK = 'hk'
    US = 'us'
    UNKNOWN = 'unknown'


class StockUtils:
    @staticmethod
    def get_market_info(ticker: str) -> dict:
        ticker = str(ticker).strip()
        is_hk = ticker.upper().endswith('.HK') or ticker.upper().endswith('.HKG')
        is_china = bool(re.match(r'^\d{6}$', ticker)) and not is_hk
        is_us = not is_china and not is_hk
        if is_china:
            return {
                'is_china': True, 'is_hk': False, 'is_us': False,
                'market': StockMarket.CHINA,
                'market_name': 'A股', 'currency_name': '人民币', 'currency_symbol': '¥',
            }
        elif is_hk:
            return {
                'is_china': False, 'is_hk': True, 'is_us': False,
                'market': StockMarket.HK,
                'market_name': '港股', 'currency_name': '港币', 'currency_symbol': 'HK$',
            }
        else:
            return {
                'is_china': False, 'is_hk': False, 'is_us': True,
                'market': StockMarket.US,
                'market_name': '美股', 'currency_name': '美元', 'currency_symbol': '$',
            }

    @staticmethod
    def identify_stock_market(symbol: str) -> StockMarket:
        info = StockUtils.get_market_info(symbol)
        if info['is_china']:
            return StockMarket.CHINA
        elif info['is_hk']:
            return StockMarket.HK
        elif info['is_us']:
            return StockMarket.US
        return StockMarket.UNKNOWN


# ============================================================
# Dataflow utils (replaces tradingagents.utils.dataflow_utils)
# ============================================================

def get_trading_date_range(end_date: str, days: int = 365):
    """返回 (start_date_str, end_date_str)，往前回溯 days 个自然日。"""
    end = datetime.strptime(end_date, '%Y-%m-%d')
    start = end - timedelta(days=days)
    return start.strftime('%Y-%m-%d'), end_date


class SavePathType(str, Enum):
    DEFAULT = 'default'
    CACHE = 'cache'
    OUTPUT = 'output'


def save_output(data: Any, path_type: Any = None, filename: str = '') -> None:
    """Stub：本环境不需要持久化输出。"""
    pass


def decorate_all_methods(decorator):
    """将 decorator 应用于类的所有公开方法。"""
    def class_decorator(cls):
        for attr_name in dir(cls):
            if not attr_name.startswith('_'):
                attr = getattr(cls, attr_name)
                if callable(attr):
                    try:
                        setattr(cls, attr_name, decorator(attr))
                    except (AttributeError, TypeError):
                        pass
        return cls
    return class_decorator


# ============================================================
# Technical indicators stub (replaces tradingagents.tools.analysis.indicators)
# ============================================================

def add_all_indicators(df):
    """Stub：原样返回 dataframe，如需真实指标可集成 TA-Lib / stockstats。"""
    return df
