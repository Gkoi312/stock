import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import requests
import time
import schedule
import logging
import json
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.image import MIMEImage
from email.mime.application import MIMEApplication
import matplotlib.pyplot as plt
import matplotlib
from decimal import Decimal
import concurrent.futures
from threading import Lock, Thread
from queue import Queue

matplotlib.use('Agg')
import seaborn as sns
from io import BytesIO
import mysql.connector
from mysql.connector import Error, pooling
from typing import Dict, List, Optional, Tuple, Any
import warnings

warnings.filterwarnings('ignore')

# ===== 配置日志 =====
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('quant_mysql.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('QuantMySQL')


def convert_decimal_to_float(obj):
    """将Decimal对象转换为float"""
    if isinstance(obj, Decimal):
        return float(obj)
    elif isinstance(obj, dict):
        return {k: convert_decimal_to_float(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [convert_decimal_to_float(item) for item in obj]
    else:
        return obj


class MySQLDatabase:
    """MySQL数据库连接池管理器"""

    def __init__(self, config: Dict):
        self.config = config
        self.pool = None
        self._init_connection_pool()

    def _init_connection_pool(self):
        """初始化连接池"""
        try:
            self.pool = pooling.MySQLConnectionPool(
                pool_name="quant_pool",
                pool_size=self.config.get('pool_size', 10),  # 增加连接池大小
                pool_reset_session=True,
                host=self.config.get('host', 'localhost'),
                user=self.config.get('user', 'guofeng'),
                password=self.config.get('password', 'gfadm123.'),
                database=self.config.get('database', 'lianghua'),
                port=self.config.get('port', 3306),
                charset='utf8mb4',
                autocommit=True
            )
            logger.info(f"MySQL连接池初始化成功，数据库: {self.config.get('database')}")

        except Error as e:
            logger.error(f"MySQL连接池初始化失败: {e}")
            raise

    def get_connection(self):
        """从连接池获取连接"""
        try:
            return self.pool.get_connection()
        except Error as e:
            logger.error(f"获取数据库连接失败: {e}")
            raise

    def execute_query(self, query: str, params: tuple = None, fetch_one: bool = False) -> Any:
        """执行查询"""
        connection = self.get_connection()
        cursor = connection.cursor(dictionary=True)

        try:
            cursor.execute(query, params or ())

            if fetch_one:
                result = cursor.fetchone()
            else:
                result = cursor.fetchall()

            # 转换Decimal为float
            if isinstance(result, dict):
                result = convert_decimal_to_float(result)
            elif isinstance(result, list):
                result = [convert_decimal_to_float(row) for row in result]

            return result

        except Error as e:
            logger.error(f"查询执行失败: {e}\n查询: {query}\n参数: {params}")
            raise
        finally:
            cursor.close()
            connection.close()

    def execute_update(self, query: str, params: tuple = None, many: bool = False) -> int:
        """执行更新/插入"""
        connection = self.get_connection()
        cursor = connection.cursor()

        try:
            if many and params:
                cursor.executemany(query, params)
            else:
                cursor.execute(query, params or ())

            connection.commit()
            return cursor.rowcount

        except Error as e:
            connection.rollback()
            logger.error(f"更新执行失败: {e}\n查询: {query}\n参数: {params}")
            raise
        finally:
            cursor.close()
            connection.close()

    def insert_analysis_result(self, data: Dict) -> int:
        """插入分析结果"""
        query = '''
                INSERT INTO analysis_results
                (timestamp, stock_code, stock_name, price, change_pct,
                 tech_score, signall, position, risk_level, indicators_json)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) \
                '''

        params = (
            data['timestamp'],
            data['stock_code'],
            data['stock_name'],
            data['price'],
            data['change_pct'],
            data['tech_score'],
            data['signall'],
            data.get('position', '待计算'),
            data['risk_level'],
            json.dumps(data['indicators_json'], ensure_ascii=False)
        )

        return self.execute_update(query, params)

    def insert_signal_history(self, data: Dict) -> int:
        """插入信号历史"""
        query = '''
                INSERT INTO signals_history
                    (timestamp, stock_code, signal_type, signal_strength, price, reason)
                VALUES (%s, %s, %s, %s, %s, %s) \
                '''

        params = (
            data['timestamp'],
            data['stock_code'],
            data['signal_type'],
            data['signal_strength'],
            data['price'],
            data['reason']
        )

        return self.execute_update(query, params)

    def get_recent_analysis(self, stock_code: str = None, limit: int = 10) -> List[Dict]:
        """获取最近的分析结果"""
        if stock_code:
            query = '''
                    SELECT *
                    FROM analysis_results
                    WHERE stock_code = %s
                    ORDER BY timestamp DESC
                        LIMIT %s \
                    '''
            params = (stock_code, limit)
        else:
            query = '''
                    SELECT *
                    FROM analysis_results
                    ORDER BY timestamp DESC
                        LIMIT %s \
                    '''
            params = (limit,)

        return self.execute_query(query, params)

    def get_stock_indicators_history(self, stock_code: str, days: int = 365) -> pd.DataFrame:
        """获取股票技术指标历史"""
        query = '''
                SELECT calc_date, open, high, low, close, volume, ma5, ma10, ma20, ma60, rsi, macd, boll_upper, boll_middle, boll_lower, atr
                FROM technical_indicators
                WHERE stock_code = %s
                  AND calc_date >= DATE_SUB(CURDATE()
                    , INTERVAL %s DAY)
                ORDER BY calc_date \
                '''

        results = self.execute_query(query, (stock_code, days))

        if results:
            df = pd.DataFrame(results)
            df['calc_date'] = pd.to_datetime(df['calc_date'])
            df.set_index('calc_date', inplace=True)
            return df

        return pd.DataFrame()

    def save_technical_indicators(self, stock_code: str, calc_date: datetime, indicators: Dict):
        """保存技术指标（包含OHLCV数据）"""
        query = '''
                INSERT INTO technical_indicators
                (stock_code, calc_date, open, high, low, close, volume,
                 ma5, ma10, ma20, ma60, rsi,
                 macd, macd_signal, macd_hist,
                 boll_upper, boll_middle, boll_lower, atr)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON DUPLICATE KEY
                UPDATE
                    open =
                VALUES (open), high =
                VALUES (high), low =
                VALUES (low), close =
                VALUES (close), volume =
                VALUES (volume), ma5 =
                VALUES (ma5), ma10 =
                VALUES (ma10), ma20 =
                VALUES (ma20), ma60 =
                VALUES (ma60), rsi =
                VALUES (rsi), macd =
                VALUES (macd), macd_signal =
                VALUES (macd_signal), macd_hist =
                VALUES (macd_hist), boll_upper =
                VALUES (boll_upper), boll_middle =
                VALUES (boll_middle), boll_lower =
                VALUES (boll_lower), atr =
                VALUES (atr) \
                '''

        # 确保所有数值都是float类型
        def ensure_float(value):
            if value is None or pd.isna(value):
                return None
            return float(value)

        params = (
            stock_code,
            calc_date.date() if isinstance(calc_date, datetime) else calc_date,
            ensure_float(indicators.get('open')),
            ensure_float(indicators.get('high')),
            ensure_float(indicators.get('low')),
            ensure_float(indicators.get('close')),
            int(indicators.get('volume', 0)) if indicators.get('volume') else None,
            ensure_float(indicators.get('ma5')),
            ensure_float(indicators.get('ma10')),
            ensure_float(indicators.get('ma20')),
            ensure_float(indicators.get('ma60')),
            ensure_float(indicators.get('rsi')),
            ensure_float(indicators.get('macd')),
            ensure_float(indicators.get('macd_signal')),
            ensure_float(indicators.get('macd_hist')),
            ensure_float(indicators.get('boll_upper')),
            ensure_float(indicators.get('boll_middle')),
            ensure_float(indicators.get('boll_lower')),
            ensure_float(indicators.get('atr'))
        )

        return self.execute_update(query, params)

    def save_historical_data(self, stock_code: str, historical_data: pd.DataFrame):
        """批量保存历史数据"""
        if historical_data.empty:
            return 0

        query = '''
                INSERT INTO technical_indicators
                    (stock_code, calc_date, open, high, low, close, volume)
                VALUES (%s, %s, %s, %s, %s, %s, %s) ON DUPLICATE KEY
                UPDATE
                    open =
                VALUES (open), high =
                VALUES (high), low =
                VALUES (low), close =
                VALUES (close), volume =
                VALUES (volume) \
                '''

        # 准备批量插入的数据
        data_to_insert = []
        for date, row in historical_data.iterrows():
            if not pd.isna(row.get('close')):  # 只保存有收盘价的数据
                data_to_insert.append((
                    stock_code,
                    date.date() if isinstance(date, datetime) else date,
                    float(row.get('open', 0)),
                    float(row.get('high', 0)),
                    float(row.get('low', 0)),
                    float(row.get('close', 0)),
                    int(row.get('volume', 0))
                ))

        if data_to_insert:
            return self.execute_update(query, params=data_to_insert, many=True)
        return 0


class TechnicalAnalyzer:
    """技术指标分析器"""

    def calculate_all(self, df: pd.DataFrame) -> pd.DataFrame:
        """计算所有技术指标"""
        if df.empty or len(df) < 20:  # 至少需要20个数据点才能计算一些指标
            logger.warning(f"数据量不足: {len(df)}个数据点，无法计算完整指标")
            return df

        result_df = df.copy()

        try:
            # 确保有必要的列，并将数据转换为float类型
            required_cols = ['open', 'high', 'low', 'close', 'volume']
            for col in required_cols:
                if col in result_df.columns:
                    result_df[col] = result_df[col].astype(float)
                else:
                    logger.error(f"数据中缺少'{col}'列")
                    return result_df

            # 移动平均线
            result_df['ma5'] = result_df['close'].rolling(window=5, min_periods=1).mean()
            result_df['ma10'] = result_df['close'].rolling(window=10, min_periods=1).mean()
            result_df['ma20'] = result_df['close'].rolling(window=20, min_periods=1).mean()
            result_df['ma60'] = result_df['close'].rolling(window=60, min_periods=1).mean()

            # 指数移动平均线
            result_df['ema12'] = result_df['close'].ewm(span=12, adjust=False, min_periods=1).mean()
            result_df['ema26'] = result_df['close'].ewm(span=26, adjust=False, min_periods=1).mean()

            # MACD
            result_df['macd'] = result_df['ema12'] - result_df['ema26']
            result_df['macd_signal'] = result_df['macd'].ewm(span=9, adjust=False, min_periods=1).mean()
            result_df['macd_hist'] = result_df['macd'] - result_df['macd_signal']

            # RSI
            result_df['rsi'] = self._calculate_rsi(result_df['close'], 14)

            # 布林带
            result_df['boll_middle'] = result_df['close'].rolling(window=20, min_periods=1).mean()
            bb_std = result_df['close'].rolling(window=20, min_periods=1).std(ddof=0)
            result_df['boll_upper'] = result_df['boll_middle'] + 2 * bb_std
            result_df['boll_lower'] = result_df['boll_middle'] - 2 * bb_std

            # 计算布林带位置（0-1之间的值，表示价格在布林带中的位置）
            with np.errstate(divide='ignore', invalid='ignore'):
                result_df['bb_position'] = (result_df['close'] - result_df['boll_lower']) / \
                                           (result_df['boll_upper'] - result_df['boll_lower'])
            result_df['bb_position'] = result_df['bb_position'].clip(0, 1)  # 限制在0-1之间

            # ATR
            if all(col in result_df.columns for col in ['high', 'low', 'close']):
                result_df['atr'] = self._calculate_atr(result_df['high'], result_df['low'], result_df['close'], 14)
            else:
                result_df['atr'] = np.nan

            # 成交量均线
            if 'volume' in result_df.columns:
                result_df['vol_ma5'] = result_df['volume'].rolling(window=5, min_periods=1).mean()

            logger.info(f"成功计算技术指标，数据量: {len(result_df)}，非空值统计:")
            for col in ['ma5', 'ma10', 'ma20', 'rsi', 'macd', 'boll_upper', 'atr']:
                if col in result_df.columns:
                    non_null = result_df[col].notna().sum()
                    logger.info(f"  {col}: {non_null}/{len(result_df)} 非空值")

        except Exception as e:
            logger.error(f"计算技术指标时出错: {e}")
            import traceback
            logger.error(traceback.format_exc())

        return result_df

    def _calculate_rsi(self, prices: pd.Series, period: int = 14) -> pd.Series:
        """计算RSI"""
        if len(prices) < period + 1:
            logger.warning(f"数据长度({len(prices)})不足计算RSI({period})，返回NaN")
            return pd.Series([np.nan] * len(prices), index=prices.index)

        try:
            # 确保价格为float类型
            prices = prices.astype(float)
            delta = prices.diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=period, min_periods=1).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=period, min_periods=1).mean()

            # 避免除零
            with np.errstate(divide='ignore', invalid='ignore'):
                rs = gain / loss
                rsi = 100 - (100 / (1 + rs))

            # 处理异常值
            rsi = rsi.fillna(50)  # 没有涨跌时设为50
            rsi = rsi.clip(0, 100)  # 限制在0-100之间

            return rsi
        except Exception as e:
            logger.error(f"计算RSI时出错: {e}")
            return pd.Series([np.nan] * len(prices), index=prices.index)

    def _calculate_atr(self, high: pd.Series, low: pd.Series,
                       close: pd.Series, period: int = 14) -> pd.Series:
        """计算ATR"""
        if len(high) < period + 1:
            logger.warning(f"数据长度({len(high)})不足计算ATR({period})，返回NaN")
            return pd.Series([np.nan] * len(high), index=high.index)

        try:
            # 确保数据为float类型
            high = high.astype(float)
            low = low.astype(float)
            close = close.astype(float)

            tr1 = high - low
            tr2 = abs(high - close.shift())
            tr3 = abs(low - close.shift())
            tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
            atr = tr.rolling(window=period, min_periods=1).mean()
            return atr
        except Exception as e:
            logger.error(f"计算ATR时出错: {e}")
            return pd.Series([np.nan] * len(high), index=high.index)


class QuantMySQLScheduler:
    """MySQL版量化定时分析调度器 - 多线程优化版"""

    def __init__(self, config: Dict):
        self.config = config
        self.db = MySQLDatabase(config['mysql_config'])
        self.stock_pool = config.get('stock_pool', [])
        self.email_config = config.get('email_config', {})
        self.tech_calculator = TechnicalAnalyzer()

        # 多线程配置
        self.max_workers = config.get('max_workers', 10)  # 最大线程数
        self.request_delay = config.get('request_delay', 0.8)  # 请求延迟(秒)

        # 运行状态
        self.is_running = False
        self.last_run_time = None
        self.analysis_count = 0

        # 线程锁，用于保护共享资源
        self.charts_lock = Lock()
        self.results_lock = Lock()

        # 创建多个会话，避免线程间共享会话导致的问题
        self.session_pool = []
        self._init_session_pool()

        logger.info(f"MySQL量化调度器初始化完成，监控{len(self.stock_pool)}只股票，使用{self.max_workers}个线程")

    def _init_session_pool(self):
        """初始化会话池"""
        for i in range(self.max_workers):
            session = requests.Session()
            session.headers.update({
                'User-Agent': f'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36_{i}',
                'Referer': 'https://quote.eastmoney.com/',
                'Accept': 'application/json, text/javascript, */*; q=0.01',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'Accept-Encoding': 'gzip, deflate, br',
                'Connection': 'keep-alive'
            })
            self.session_pool.append(session)

    def _get_session(self, thread_id: int = 0):
        """获取会话 - 线程安全"""
        return self.session_pool[thread_id % len(self.session_pool)]

    def get_realtime_data(self, stock_code: str, thread_id: int = 0) -> Optional[Dict]:
        """获取实时数据 - 线程安全"""
        try:
            if stock_code.startswith('6'):
                market = 'sh'
            else:
                market = 'sz'

            session = self._get_session(thread_id)
            url = f"http://qt.gtimg.cn/q={market}{stock_code}"
            response = session.get(url, timeout=10)
            response.encoding = 'gbk'
            data = response.text

            if '~' in data:
                parts = data.split('~')
                if len(parts) > 30:
                    return {
                        'code': stock_code,
                        'name': parts[1],
                        'price': float(parts[3]) if parts[3] else 0.0,
                        'prev_close': float(parts[4]) if parts[4] else 0.0,
                        'change_pct': round((float(parts[3]) - float(parts[4])) / float(parts[4]) * 100, 2) if parts[
                                                                                                                   3] and
                                                                                                               parts[
                                                                                                                   4] else 0.0,
                        'open': float(parts[5]) if parts[5] else 0.0,
                        'high': float(parts[33]) if parts[33] else 0.0,
                        'low': float(parts[34]) if parts[34] else 0.0,
                        'volume': int(parts[6]) * 100 if parts[6] else 0,
                        'amount': float(parts[37]) * 10000 if parts[37] else 0.0,
                        'time': parts[30] if parts[30] else '',
                        'source': 'tencent'
                    }
        except Exception as e:
            logger.error(f"获取{stock_code}实时数据失败: {e}")

        return None

    def get_historical_data_from_eastmoney(self, stock_code: str, days: int = 365, thread_id: int = 0) -> pd.DataFrame:
        """从东方财富获取历史数据 - 线程安全"""
        try:
            # 确定市场前缀
            if stock_code.startswith('6'):
                secid = f"1.{stock_code}"
            else:
                secid = f"0.{stock_code}"

            # 计算开始和结束日期
            end_date = datetime.now()
            start_date = end_date - timedelta(days=days)

            # 东方财富API接口
            url = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
            params = {
                'secid': secid,
                'klt': 101,  # 日K线
                'fqt': 1,  # 前复权
                'beg': start_date.strftime('%Y%m%d'),
                'end': end_date.strftime('%Y%m%d'),
                'lmt': 1000,  # 限制返回条数
                'fields1': 'f1,f2,f3,f4,f5,f6',
                'fields2': 'f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61'
            }

            logger.info(f"线程{thread_id}: 从东方财富获取{stock_code}历史数据")

            session = self._get_session(thread_id)
            response = session.get(url, params=params, timeout=15)
            data = response.json()

            if data.get('rc') == 0 and 'data' in data and 'klines' in data['data']:
                klines = data['data']['klines']
                records = []

                for kline in klines:
                    items = kline.split(',')
                    if len(items) >= 11:
                        try:
                            record = {
                                'date': pd.to_datetime(items[0]),
                                'open': float(items[1]),
                                'close': float(items[2]),
                                'high': float(items[3]),
                                'low': float(items[4]),
                                'volume': float(items[5]),
                                'amount': float(items[6]),
                                'amplitude': float(items[7]),  # 振幅
                                'change_pct': float(items[8]),  # 涨跌幅
                                'change_amount': float(items[9]),  # 涨跌额
                                'turnover_rate': float(items[10])  # 换手率
                            }
                            records.append(record)
                        except (ValueError, IndexError) as e:
                            logger.warning(f"解析数据失败: {kline}, 错误: {e}")
                            continue

                if records:
                    df = pd.DataFrame(records)
                    df.set_index('date', inplace=True)
                    df.sort_index(inplace=True)

                    # 只保留必要的列
                    if all(col in df.columns for col in ['open', 'high', 'low', 'close', 'volume']):
                        df = df[['open', 'high', 'low', 'close', 'volume']].copy()

                    logger.info(f"线程{thread_id}: 成功从东方财富获取{stock_code}历史数据: {len(df)}条记录")
                    return df

            logger.warning(f"线程{thread_id}: 东方财富接口返回数据格式异常: {stock_code}")

        except Exception as e:
            logger.error(f"线程{thread_id}: 从东方财富获取{stock_code}历史数据失败: {e}")

        return pd.DataFrame()

    def get_historical_data(self, stock_code: str, days: int = 365, thread_id: int = 0) -> pd.DataFrame:
        """获取历史数据 - 线程安全"""
        try:
            # 1. 首先尝试从数据库获取
            db_data = self.db.get_stock_indicators_history(stock_code, days)

            # 检查是否获取到足够的数据
            if not db_data.empty and len(db_data) >= 60:  # 至少需要60个数据点才能计算技术指标
                logger.info(f"线程{thread_id}: 从数据库加载{stock_code}历史数据: {len(db_data)}天")

                # 确保数据库数据包含OHLCV字段
                required_cols = ['open', 'high', 'low', 'close', 'volume']
                if all(col in db_data.columns for col in required_cols):
                    # 数据库已经有计算好的技术指标，直接返回
                    # 确保数据类型是float
                    for col in db_data.columns:
                        if db_data[col].dtype == 'object':  # 可能是Decimal类型
                            db_data[col] = pd.to_numeric(db_data[col], errors='coerce')
                    return db_data

            # 2. 数据库数据不足，从东方财富获取
            logger.info(f"线程{thread_id}: 数据库数据不足，从东方财富获取{stock_code}历史数据")
            eastmoney_data = self.get_historical_data_from_eastmoney(stock_code, days, thread_id)

            if not eastmoney_data.empty and len(eastmoney_data) >= 60:
                # 保存获取的基础数据到数据库
                saved_count = self.db.save_historical_data(stock_code, eastmoney_data)
                logger.info(f"线程{thread_id}: 保存{stock_code}基础数据到数据库: {saved_count}条")

                # 计算技术指标
                indicators = self.tech_calculator.calculate_all(eastmoney_data)

                if not indicators.empty:
                    # 保存技术指标到数据库
                    save_count = 0
                    for date, row in indicators.iterrows():
                        if not pd.isna(row.get('ma5')):  # 确保有足够数据计算指标
                            # 将行转换为字典，确保值为float类型
                            row_dict = {k: (float(v) if not pd.isna(v) else None) for k, v in row.items()}
                            self.db.save_technical_indicators(
                                stock_code,
                                date,
                                row_dict
                            )
                            save_count += 1

                    logger.info(f"线程{thread_id}: 计算并保存{stock_code}技术指标: {save_count}条")
                    return indicators
                else:
                    logger.warning(f"线程{thread_id}: 计算{stock_code}技术指标失败，返回原始数据")
                    return eastmoney_data

            elif not eastmoney_data.empty:
                logger.warning(f"线程{thread_id}: {stock_code}从东方财富获取的数据不足60天，只有{len(eastmoney_data)}天")
                # 仍然保存获取的数据
                self.db.save_historical_data(stock_code, eastmoney_data)
                return eastmoney_data

            # 3. 如果东方财富也失败，生成模拟数据（保留原逻辑作为最后手段）
            logger.warning(f"线程{thread_id}: {stock_code}所有数据源均失败，生成模拟数据")
            return self._generate_mock_historical_data(stock_code, days)

        except Exception as e:
            logger.error(f"线程{thread_id}: 获取{stock_code}历史数据失败: {e}")
            return self._generate_mock_historical_data(stock_code, days)

    def _generate_mock_historical_data(self, stock_code: str, days: int) -> pd.DataFrame:
        """生成模拟历史数据"""
        np.random.seed(hash(stock_code) % 10000)

        dates = pd.date_range(end=datetime.now(), periods=days, freq='B')
        base_price = np.random.uniform(10, 50)

        prices = []
        current = base_price

        for i in range(days):
            change = np.random.normal(0, 0.02)
            current = max(0.1, current * (1 + change))

            open_price = current * np.random.uniform(0.99, 1.01)
            close_price = current * np.random.uniform(0.99, 1.01)
            high = max(open_price, close_price) * np.random.uniform(1.00, 1.03)
            low = min(open_price, close_price) * np.random.uniform(0.97, 1.00)
            volume = np.random.randint(1000000, 10000000)

            prices.append({
                'date': dates[i],
                'open': round(open_price, 2),
                'high': round(high, 2),
                'low': round(low, 2),
                'close': round(close_price, 2),
                'volume': volume
            })

        df = pd.DataFrame(prices)
        df.set_index('date', inplace=True)
        return df

    def analyze_single_stock(self, stock_code: str, thread_id: int = 0) -> Tuple[str, Dict]:
        """分析单只股票 - 线程安全版本"""
        try:
            # 添加小延迟避免请求过于密集
            time.sleep(thread_id * self.request_delay)

            # 获取实时数据
            realtime = self.get_realtime_data(stock_code, thread_id)
            if not realtime:
                return stock_code, {'error': '无法获取实时数据'}

            # 获取历史数据
            historical = self.get_historical_data(stock_code, 120, thread_id)  # 获取120天数据以确保有足够数据
            if historical.empty:
                return stock_code, {'error': '无法获取历史数据'}

            # 确保有足够数据
            if len(historical) < 60:
                logger.warning(f"线程{thread_id}: {stock_code}历史数据不足({len(historical)}天)，可能影响分析精度")

            # 确保所有数值列都是float类型
            for col in historical.columns:
                if historical[col].dtype == 'object':
                    historical[col] = pd.to_numeric(historical[col], errors='coerce')

            # 计算技术指标
            indicators = self.tech_calculator.calculate_all(historical)

            if indicators.empty:
                return stock_code, {'error': '无法计算技术指标'}

            # 获取最新指标 - 确保不是NaN
            latest_indicators = indicators.iloc[-1] if not indicators.empty else {}

            # 检查关键指标是否为NaN
            critical_indicators = ['ma5', 'ma10', 'ma20', 'rsi', 'macd']
            nan_indicators = [ind for ind in critical_indicators
                              if ind in latest_indicators and pd.isna(latest_indicators[ind])]

            if nan_indicators:
                logger.warning(f"线程{thread_id}: {stock_code}关键指标为NaN: {nan_indicators}")
                # 尝试使用向前填充的方法处理NaN
                indicators_filled = indicators.ffill()
                latest_indicators = indicators_filled.iloc[-1]

                # 如果仍然有NaN，使用默认值
                for indicator in critical_indicators:
                    if indicator in latest_indicators and pd.isna(latest_indicators[indicator]):
                        if indicator == 'rsi':
                            latest_indicators[indicator] = 50
                        elif indicator.startswith('ma'):
                            latest_indicators[indicator] = float(latest_indicators.get('close', 0))
                        elif indicator == 'macd':
                            latest_indicators[indicator] = 0

            # 生成信号
            signals = self._generate_signals(indicators)

            # 计算综合评分
            tech_score = self._calculate_tech_score(latest_indicators, signals)

            # 生成交易信号
            trade_signal = self._generate_trade_signal(tech_score, latest_indicators)

            # 风险等级
            risk_level = self._assess_risk(indicators, tech_score)

            # 保存技术指标到数据库
            if not indicators.empty:
                # 只保存最新数据的技术指标
                indicators_dict = {k: (float(v) if not pd.isna(v) else None) for k, v in latest_indicators.items()}
                self.db.save_technical_indicators(
                    stock_code,
                    datetime.now(),
                    indicators_dict
                )

            # 准备指标字典，确保没有NaN值
            indicators_dict = {}
            for key, value in latest_indicators.items():
                if pd.isna(value):
                    if key == 'rsi':
                        indicators_dict[key] = 50.0
                    elif key.startswith('ma') or key.startswith('boll'):
                        indicators_dict[key] = float(indicators_dict.get('close', 0))
                    elif key == 'macd':
                        indicators_dict[key] = 0.0
                    else:
                        indicators_dict[key] = 0.0
                else:
                    indicators_dict[key] = float(value)

            # 保存分析结果到数据库
            analysis_data = {
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'stock_code': stock_code,
                'stock_name': realtime['name'],
                'price': float(realtime['price']),
                'change_pct': float(realtime['change_pct']),
                'tech_score': float(tech_score),
                'signall': trade_signal,
                'risk_level': risk_level,
                'indicators_json': indicators_dict
            }

            self.db.insert_analysis_result(analysis_data)

            # 检查是否需要发送信号通知
            if trade_signal in ['STRONG_BUY', 'STRONG_SELL']:
                signal_data = {
                    'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    'stock_code': stock_code,
                    'signal_type': trade_signal,
                    'signal_strength': '强',
                    'price': float(realtime['price']),
                    'reason': f'技术评分: {tech_score:.1f}，触发{trade_signal}信号'
                }
                self.db.insert_signal_history(signal_data)

            result = {
                'success': True,
                'stock_info': {
                    'code': stock_code,
                    'name': realtime['name'],
                    'price': float(realtime['price']),
                    'change_pct': float(realtime['change_pct']),
                    'volume': int(realtime['volume']),
                    'time': realtime['time']
                },
                'technical': {
                    'score': float(tech_score),
                    'signall': trade_signal,
                    'risk_level': risk_level,
                    'indicators': indicators_dict
                },
                'signals': signals,
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }

            logger.info(f"线程{thread_id}: 完成分析{stock_code}: 评分{tech_score:.1f}, 信号{trade_signal}")
            return stock_code, result

        except Exception as e:
            logger.error(f"线程{thread_id}: 分析{stock_code}失败: {e}")
            return stock_code, {'error': str(e)}

    def _generate_signals(self, indicators_df: pd.DataFrame) -> List[str]:
        """生成技术信号"""
        if indicators_df.empty:
            return []

        # 使用最后一行，但确保不是NaN
        latest = indicators_df.iloc[-1].copy()

        # 处理NaN值
        for key in ['ma5', 'ma10', 'ma20', 'rsi', 'macd', 'macd_signal', 'bb_position']:
            if key in latest and pd.isna(latest[key]):
                if key == 'rsi':
                    latest[key] = 50
                elif key == 'bb_position':
                    latest[key] = 0.5
                elif key.startswith('ma'):
                    latest[key] = latest.get('close', 0)
                else:
                    latest[key] = 0

        signals = []

        # MA信号
        ma5 = float(latest.get('ma5', 0))
        ma10 = float(latest.get('ma10', 0))
        ma20 = float(latest.get('ma20', 0))

        if not (pd.isna(ma5) or pd.isna(ma10) or pd.isna(ma20)):
            if ma5 > ma10 > ma20:
                signals.append('多头排列')
            elif ma5 < ma10 < ma20:
                signals.append('空头排列')

        # RSI信号
        rsi = float(latest.get('rsi', 50))
        if not pd.isna(rsi):
            if rsi > 70:
                signals.append('RSI超买')
            elif rsi < 30:
                signals.append('RSI超卖')

        # MACD信号
        macd = float(latest.get('macd', 0))
        macd_signal = float(latest.get('macd_signal', 0))
        if not (pd.isna(macd) or pd.isna(macd_signal)):
            if macd > macd_signal:
                signals.append('MACD金叉')
            elif macd < macd_signal:
                signals.append('MACD死叉')

        # 布林带信号
        bb_position = float(latest.get('bb_position', 0.5))
        if not pd.isna(bb_position):
            if bb_position > 0.8:
                signals.append('布林上轨')
            elif bb_position < 0.2:
                signals.append('布林下轨')

        return signals

    def _calculate_tech_score(self, indicators: pd.Series, signals: List[str]) -> float:
        """计算技术评分"""
        if indicators.empty:
            return 50.0

        score = 50.0

        # RSI权重
        rsi = float(indicators.get('rsi', 50))
        if pd.isna(rsi):
            rsi = 50

        if 40 <= rsi <= 60:
            score += 10
        elif rsi < 30:
            score += 15
        elif rsi > 70:
            score -= 10

        # 均线排列权重
        if '多头排列' in signals:
            score += 15
        elif '空头排列' in signals:
            score -= 10

        # MACD权重
        if 'MACD金叉' in signals:
            score += 10
        elif 'MACD死叉' in signals:
            score -= 10

        # 布林带位置权重
        bb_position = float(indicators.get('bb_position', 0.5))
        if pd.isna(bb_position):
            bb_position = 0.5

        if bb_position < 0.3:
            score += 10
        elif bb_position > 0.7:
            score -= 10

        # 限制范围
        return max(0, min(100, round(score, 1)))

    def _generate_trade_signal(self, tech_score: float, indicators: pd.Series) -> str:
        """生成交易信号"""
        if tech_score >= 80:
            return 'STRONG_BUY'
        elif tech_score >= 70:
            return 'BUY'
        elif tech_score >= 40:
            return 'HOLD'
        elif tech_score >= 20:
            return 'SELL'
        else:
            return 'STRONG_SELL'

    def _assess_risk(self, indicators_df: pd.DataFrame, tech_score: float) -> str:
        """评估风险等级"""
        if indicators_df.empty:
            return '未知'

        latest = indicators_df.iloc[-1]

        # 基于波动率
        atr = float(latest.get('atr', 0))
        price = float(latest.get('close', 1))

        if pd.isna(atr) or pd.isna(price) or price == 0:
            volatility = 0
        else:
            volatility = atr / price

        if tech_score < 30 or volatility > 0.05:
            return '高'
        elif tech_score < 50 or volatility > 0.03:
            return '中'
        else:
            return '低'

    # ===== 多线程分析模块 =====

    def run_analysis_task(self):
        """执行分析任务 - 多线程版本"""
        logger.info(f"开始执行第 {self.analysis_count + 1} 次分析任务")
        start_time = time.time()

        try:
            # 使用线程池并发分析所有股票
            all_results = {}
            charts = {}

            logger.info(f"使用{self.max_workers}个线程分析{len(self.stock_pool)}只股票")

            # 创建线程池
            with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                # 为每个股票创建任务
                future_to_stock = {}
                for i, stock_code in enumerate(self.stock_pool):
                    # 提交任务到线程池
                    future = executor.submit(self.analyze_single_stock, stock_code, i % self.max_workers)
                    future_to_stock[future] = stock_code

                # 收集结果
                completed = 0
                for future in concurrent.futures.as_completed(future_to_stock):
                    stock_code = future_to_stock[future]
                    try:
                        code, result = future.result()
                        all_results[code] = result
                        completed += 1

                        # 记录进度
                        progress = (completed / len(self.stock_pool)) * 100
                        logger.info(f"进度: {completed}/{len(self.stock_pool)} ({progress:.1f}%) - 完成{stock_code}")

                        # 如果分析成功，生成图表（在主线程中串行处理，避免线程安全问题）
                        if result.get('success'):
                            historical = self.get_historical_data(stock_code, 30, 0)
                            if not historical.empty:
                                # 创建价格走势图
                                price_chart = self.create_stock_chart(
                                    stock_code,
                                    result['stock_info']['name'],
                                    historical
                                )
                                if price_chart:
                                    with self.charts_lock:
                                        charts[f'{stock_code}_price'] = price_chart

                                # 计算技术指标
                                indicators = self.tech_calculator.calculate_all(historical)
                                # 创建技术指标图
                                tech_chart = self.create_technical_chart(
                                    indicators.tail(20),  # 最近20天
                                    result['stock_info']['name']
                                )
                                if tech_chart:
                                    with self.charts_lock:
                                        charts[f'{stock_code}_tech'] = tech_chart
                    except Exception as e:
                        logger.error(f"处理{stock_code}结果时出错: {e}")
                        all_results[stock_code] = {'error': str(e)}

            # 发送邮件报告
            if all_results:
                self.send_email_report(all_results, charts)

            # 更新状态
            self.analysis_count += 1
            self.last_run_time = datetime.now()

            elapsed_time = time.time() - start_time
            logger.info(
                f"分析任务完成，耗时: {elapsed_time:.1f}秒，平均每只股票: {elapsed_time / len(self.stock_pool):.2f}秒")

            return all_results

        except Exception as e:
            logger.error(f"分析任务执行失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return None

    # ===== 可视化模块 =====

    def create_stock_chart(self, stock_code: str, stock_name: str,
                           historical_data: pd.DataFrame) -> BytesIO:
        """创建股票走势图表"""
        try:
            plt.style.use('seaborn-v0_8-darkgrid')
            fig, axes = plt.subplots(3, 1, figsize=(12, 10),
                                     gridspec_kw={'height_ratios': [3, 1, 1]})

            # 子图1: 价格和移动平均线
            ax1 = axes[0]
            if 'close' in historical_data.columns:
                ax1.plot(historical_data.index, historical_data['close'],
                         label='收盘价', linewidth=2, color='#1f77b4')

            # 添加移动平均线
            for period, color in [(5, '#ff7f0e'), (10, '#2ca02c'), (20, '#d62728')]:
                ma_key = f'ma{period}'
                if ma_key in historical_data.columns:
                    ax1.plot(historical_data.index, historical_data[ma_key],
                             label=f'MA{period}', linewidth=1, color=color, alpha=0.7)

            ax1.set_title(f'{stock_name} ({stock_code}) 价格走势', fontsize=14, fontweight='bold')
            ax1.set_ylabel('价格 (元)', fontsize=10)
            ax1.legend(loc='upper left', fontsize=9)
            ax1.grid(True, alpha=0.3)

            # 子图2: 成交量
            ax2 = axes[1]
            if 'volume' in historical_data.columns:
                ax2.bar(historical_data.index, historical_data['volume'],
                        color='skyblue', alpha=0.7)
                ax2.set_ylabel('成交量', fontsize=10)
                ax2.grid(True, alpha=0.3)

            # 子图3: RSI指标
            ax3 = axes[2]
            if 'rsi' in historical_data.columns:
                ax3.plot(historical_data.index, historical_data['rsi'],
                         label='RSI', linewidth=1.5, color='#9467bd')
                ax3.axhline(y=70, color='r', linestyle='--', alpha=0.5, label='超买线')
                ax3.axhline(y=30, color='g', linestyle='--', alpha=0.5, label='超卖线')
                ax3.axhline(y=50, color='gray', linestyle='-', alpha=0.3)
                ax3.set_ylabel('RSI', fontsize=10)
                ax3.set_xlabel('日期', fontsize=10)
                ax3.legend(loc='upper left', fontsize=8)
                ax3.set_ylim(0, 100)
                ax3.grid(True, alpha=0.3)

            plt.tight_layout()

            # 保存到内存
            img_buffer = BytesIO()
            plt.savefig(img_buffer, format='png', dpi=100, bbox_inches='tight')
            img_buffer.seek(0)
            plt.close(fig)

            return img_buffer

        except Exception as e:
            logger.error(f"创建图表失败: {e}")
            return None

    def create_technical_chart(self, indicators_df: pd.DataFrame,
                               stock_name: str) -> BytesIO:
        """创建技术指标图表"""
        try:
            fig, axes = plt.subplots(2, 2, figsize=(12, 8))
            fig.suptitle(f'{stock_name} 技术指标分析', fontsize=14, fontweight='bold')

            # MACD图
            ax1 = axes[0, 0]
            if 'macd' in indicators_df.columns and 'macd_signal' in indicators_df.columns:
                ax1.plot(indicators_df.index, indicators_df['macd'],
                         label='MACD', linewidth=1.5, color='blue')
                ax1.plot(indicators_df.index, indicators_df['macd_signal'],
                         label='Signal', linewidth=1.5, color='red')
                if 'macd_hist' in indicators_df.columns:
                    ax1.bar(indicators_df.index, indicators_df['macd_hist'],
                            color=['green' if x >= 0 else 'red' for x in indicators_df['macd_hist']],
                            alpha=0.5)
                ax1.set_title('MACD指标')
                ax1.legend(fontsize=8)
                ax1.grid(True, alpha=0.3)

            # 布林带图
            ax2 = axes[0, 1]
            if all(col in indicators_df.columns for col in ['boll_upper', 'boll_middle', 'boll_lower']):
                ax2.plot(indicators_df.index, indicators_df['boll_upper'],
                         label='上轨', linewidth=1, color='red', alpha=0.7)
                ax2.plot(indicators_df.index, indicators_df['boll_middle'],
                         label='中轨', linewidth=1.5, color='blue')
                ax2.plot(indicators_df.index, indicators_df['boll_lower'],
                         label='下轨', linewidth=1, color='green', alpha=0.7)
                if 'close' in indicators_df.columns:
                    ax2.fill_between(indicators_df.index,
                                     indicators_df['boll_upper'],
                                     indicators_df['boll_lower'],
                                     alpha=0.1, color='gray')
                ax2.set_title('布林带')
                ax2.legend(fontsize=8)
                ax2.grid(True, alpha=0.3)

            # RSI图
            ax3 = axes[1, 0]
            if 'rsi' in indicators_df.columns:
                ax3.plot(indicators_df.index, indicators_df['rsi'],
                         label='RSI', linewidth=1.5, color='purple')
                ax3.axhline(y=70, color='r', linestyle='--', alpha=0.5)
                ax3.axhline(y=30, color='g', linestyle='--', alpha=0.5)
                ax3.axhline(y=50, color='gray', linestyle='-', alpha=0.3)
                ax3.set_ylim(0, 100)
                ax3.set_title('RSI相对强弱指数')
                ax3.legend(fontsize=8)
                ax3.grid(True, alpha=0.3)

            # 成交量图
            ax4 = axes[1, 1]
            if 'volume' in indicators_df.columns:
                ax4.bar(indicators_df.index, indicators_df['volume'],
                        color='skyblue', alpha=0.7)
                if 'vol_ma5' in indicators_df.columns:
                    ax4.plot(indicators_df.index, indicators_df['vol_ma5'],
                             label='5日均量', linewidth=1.5, color='red')
                ax4.set_title('成交量分析')
                ax4.legend(fontsize=8)
                ax4.grid(True, alpha=0.3)

            plt.tight_layout()

            img_buffer = BytesIO()
            plt.savefig(img_buffer, format='png', dpi=100, bbox_inches='tight')
            img_buffer.seek(0)
            plt.close(fig)

            return img_buffer

        except Exception as e:
            logger.error(f"创建技术指标图表失败: {e}")
            return None

    # ===== 邮件生成模块 =====

    def generate_html_report(self, analysis_results: Dict) -> str:
        """生成HTML格式的报告"""

        # 生成汇总表格HTML
        summary_table = '''
        <table border="1" style="border-collapse: collapse; width: 100%; margin: 15px 0;">
            <tr style="background-color: #4CAF50; color: white;">
                <th style="padding: 10px;">股票</th>
                <th style="padding: 10px;">当前价</th>
                <th style="padding: 10px;">涨跌幅</th>
                <th style="padding: 10px;">技术评分</th>
                <th style="padding: 10px;">交易信号</th>
                <th style="padding: 10px;">风险等级</th>
                <th style="padding: 10px;">关键指标</th>
            </tr>
        '''

        for code, result in analysis_results.items():
            if 'error' in result:
                continue

            stock_info = result['stock_info']
            technical = result['technical']

            # 根据信号设置颜色
            signal_color = {
                'STRONG_BUY': '#00FF00',
                'BUY': '#90EE90',
                'HOLD': '#FFFF00',
                'SELL': '#FFA500',
                'STRONG_SELL': '#FF0000'
            }.get(technical['signall'], '#CCCCCC')

            # 根据风险设置颜色
            risk_color = {
                '低': '#00FF00',
                '中': '#FFFF00',
                '高': '#FF0000'
            }.get(technical['risk_level'], '#CCCCCC')

            # 关键指标
            indicators = technical['indicators']
            key_metrics = f"RSI: {indicators.get('rsi', 0):.1f}<br>MA5: {indicators.get('ma5', 0):.2f}<br>MACD: {indicators.get('macd', 0):.4f}<br>VOLUME: {indicators.get('volume', 0)}"

            summary_table += f'''
            <tr>
                <td style="padding: 8px;"><b>{stock_info['name']}</b><br>({code})</td>
                <td style="padding: 8px;">¥{stock_info['price']:.2f}</td>
                <td style="padding: 8px; color: {'red' if stock_info['change_pct'] < 0 else 'green'}">
                    {stock_info['change_pct']:+.2f}%
                </td>
                <td style="padding: 8px;">{technical['score']:.1f}/100</td>
                <td style="padding: 8px; background-color: {signal_color};">
                    {technical['signall']}
                </td>
                <td style="padding: 8px; background-color: {risk_color};">
                    {technical['risk_level']}
                </td>
                <td style="padding: 8px; font-size: 12px;">{key_metrics}</td>
            </tr>
            '''

        summary_table += '</table>'

        # 生成完整HTML报告
        current_time = datetime.now().strftime('%Y年%m月%d日 %H:%M:%S')

        html_content = f'''
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>A股量化分析报告 (MySQL版)</title>
            <style>
                body {{
                    font-family: 'Microsoft YaHei', Arial, sans-serif;
                    line-height: 1.6;
                    color: #333;
                    max-width: 1200px;
                    margin: 0 auto;
                    padding: 20px;
                }}
                .header {{
                    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                    color: white;
                    padding: 30px;
                    border-radius: 10px;
                    margin-bottom: 30px;
                    text-align: center;
                }}
                .summary {{
                    background-color: #f8f9fa;
                    padding: 20px;
                    border-radius: 8px;
                    margin: 20px 0;
                }}
                .signal-box {{
                    padding: 15px;
                    margin: 10px 0;
                    border-left: 5px solid;
                    border-radius: 5px;
                }}
                .buy-signal {{ border-color: #28a745; background-color: #d4edda; }}
                .sell-signal {{ border-color: #dc3545; background-color: #f8d7da; }}
                .hold-signal {{ border-color: #ffc107; background-color: #fff3cd; }}
                .chart-container {{
                    margin: 20px 0;
                    text-align: center;
                }}
                .chart-container img {{
                    max-width: 100%;
                    border-radius: 8px;
                    box-shadow: 0 4px 6px rgba(0,0,0,0.1);
                }}
                .footer {{
                    margin-top: 40px;
                    padding-top: 20px;
                    border-top: 1px solid #eee;
                    color: #666;
                    font-size: 12px;
                    text-align: center;
                }}
                table {{
                    width: 100%;
                    margin: 20px 0;
                    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
                }}
                th {{
                    background-color: #4CAF50;
                    color: white;
                    padding: 12px;
                    text-align: left;
                }}
                td {{
                    padding: 10px;
                    border-bottom: 1px solid #ddd;
                }}
                tr:hover {{ background-color: #f5f5f5; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1>📈 A股量化分析报告</h1>
                <p>生成时间: {current_time} | 分析股票: {len(analysis_results)} 只</p>
            </div>

            <div class="summary">
                <h2>📊 分析概览</h2>
                {summary_table}
            </div>

            <div class="signal-summary">
                <h2>🚨 重要信号提醒</h2>
        '''

        # 添加重要信号
        strong_signals = []
        for code, result in analysis_results.items():
            if 'error' in result:
                continue

            technical = result['technical']
            if technical['signall'] in ['STRONG_BUY', 'STRONG_SELL']:
                stock_info = result['stock_info']
                signal_class = 'buy-signal' if technical['signall'] == 'STRONG_BUY' else 'sell-signal'

                html_content += f'''
                <div class="signal-box {signal_class}">
                    <h3>{stock_info['name']} ({code}) - {technical['signall']}</h3>
                    <p>价格: ¥{stock_info['price']:.2f} | 评分: {technical['score']:.1f}/100</p>
                    <p>风险等级: {technical['risk_level']} | 建议: {'强烈买入' if technical['signall'] == 'STRONG_BUY' else '强烈卖出'}</p>
                </div>
                '''

        html_content += '''
            </div>

            <div class="chart-container">
                <h2>📈 技术分析图表</h2>
                <p>以下是系统生成的技术分析图表，包含价格走势、成交量和技术指标</p>
                <!-- 图表将通过附件形式添加 -->
                <p style="color: #666; font-style: italic;">图表已作为附件添加到邮件中</p>
            </div>

            <div class="footer">
                <p>📋 报告说明:</p>
                <ul style="list-style: none; padding: 0; text-align: left; display: inline-block;">
                    <li>• 本报告由量化分析系统自动生成</li>
                    <li>• 技术评分范围: 0-100分，越高表示技术面越强</li>
                    <li>• 交易信号: STRONG_BUY(≥80), BUY(70-79), HOLD(40-69), SELL(20-39), STRONG_SELL(≤19)</li>
                    <li>• 风险提示: 股市有风险，投资需谨慎。本报告仅供参考，不构成投资建议。</li>
                </ul>
                <p style="margin-top: 20px;">系统版本: v4.0|下次分析: ''' + \
                        (datetime.now() + timedelta(minutes=self.config.get('analysis_interval', 30))).strftime(
                            '%H:%M') + \
                        '''</p>
                    </div>
                </body>
                </html>
                '''

        return html_content

    def send_email_report(self, analysis_results: Dict, charts: Dict = None):
        """发送邮件报告"""
        if not self.email_config:
            logger.warning("未配置邮箱，跳过邮件发送")
            return False

        try:
            # 创建邮件
            msg = MIMEMultipart()
            msg['From'] = self.email_config['from_addr']
            msg['To'] = self.email_config['to_addr']
            msg['Subject'] = f"A股量化分析报告(MySQL-多线程) {datetime.now().strftime('%m-%d %H:%M')}"

            # 生成HTML报告
            html_content = self.generate_html_report(analysis_results)
            msg.attach(MIMEText(html_content, 'html', 'utf-8'))

            # 添加图表附件
            if charts:
                for chart_name, chart_buffer in charts.items():
                    if chart_buffer:
                        image = MIMEImage(chart_buffer.getvalue())
                        image.add_header('Content-Disposition', 'attachment',
                                         filename=f'{chart_name}.png')
                        image.add_header('Content-ID', f'<{chart_name}>')
                        msg.attach(image)

            # 添加数据附件 (CSV格式)
            try:
                # 创建数据表格
                data_rows = []
                for code, result in analysis_results.items():
                    if 'error' in result:
                        continue

                    stock_info = result['stock_info']
                    technical = result['technical']

                    data_rows.append({
                        '股票代码': code,
                        '股票名称': stock_info['name'],
                        '当前价格': stock_info['price'],
                        '涨跌幅%': stock_info['change_pct'],
                        '技术评分': technical['score'],
                        '交易信号': technical['signall'],
                        '风险等级': technical['risk_level'],
                        'RSI': technical['indicators'].get('rsi', 0),
                        'MA5': technical['indicators'].get('ma5', 0),
                        'MACD': technical['indicators'].get('macd', 0)
                    })

                if data_rows:
                    df = pd.DataFrame(data_rows)
                    csv_buffer = BytesIO()
                    df.to_csv(csv_buffer, index=False, encoding='utf-8-sig')
                    csv_buffer.seek(0)

                    csv_attachment = MIMEApplication(csv_buffer.getvalue())
                    csv_attachment.add_header('Content-Disposition', 'attachment',
                                              filename=f'quant_data_mysql_{datetime.now().strftime("%Y%m%d_%H%M")}.csv')
                    msg.attach(csv_attachment)
            except Exception as e:
                logger.error(f"生成数据附件失败: {e}")

            # 发送邮件
            smtp = smtplib.SMTP_SSL(self.email_config['smtp_server'], self.email_config['smtp_port'])
            smtp.login(self.email_config['from_addr'], self.email_config['password'])
            smtp.send_message(msg)
            smtp.quit()

            logger.info(f"邮件发送成功: {self.email_config['to_addr']}")
            return True

        except Exception as e:
            logger.error(f"邮件发送失败: {e}")
            return False

    # ===== 定时任务模块 =====

    def is_trading_hours(self) -> bool:
        """判断是否为交易时间"""
        now = datetime.now()
        weekday = now.weekday()

        # 周末非交易时间
        if weekday >= 5:
            return False

        current_time = now.time()

        # 交易时间段: 9:30-11:30, 13:00-15:00
        morning_start = datetime.strptime("09:25", "%H:%M").time()
        morning_end = datetime.strptime("11:35", "%H:%M").time()
        afternoon_start = datetime.strptime("12:55", "%H:%M").time()
        afternoon_end = datetime.strptime("15:05", "%H:%M").time()

        return ((morning_start <= current_time <= morning_end) or
                (afternoon_start <= current_time <= afternoon_end))

    def schedule_analysis(self):
        """安排定时任务"""
        interval_minutes = self.config.get('analysis_interval', 30)

        # 使用schedule库安排定时任务
        schedule.every(interval_minutes).minutes.do(self._scheduled_task)

        logger.info(f"定时任务已安排，每 {interval_minutes} 分钟执行一次")

        # 立即执行一次
        self._scheduled_task()

        # 保持调度运行
        while self.is_running:
            schedule.run_pending()

            # 检查是否需要只在交易时间运行
            if self.config.get('trading_hours_only', True):
                if not self.is_trading_hours():
                    logger.info("当前为非交易时间，暂停调度")
                    # 等待到下一个交易时段
                    self._wait_until_trading_hours()
                    continue

            time.sleep(60)  # 每分钟检查一次

    def _scheduled_task(self):
        """定时任务包装器"""
        try:
            if self.config.get('trading_hours_only', True) and not self.is_trading_hours():
                logger.info("当前为非交易时间，跳过分析")
                return

            self.run_analysis_task()

        except Exception as e:
            logger.error(f"定时任务执行异常: {e}")

    def _wait_until_trading_hours(self):
        """等待到交易时间"""
        while not self.is_trading_hours() and self.is_running:
            # 计算到下一个交易时段的等待时间
            now = datetime.now()

            if now.time() < datetime.strptime("09:25", "%H:%M").time():
                # 等待到早上开盘
                target = datetime.combine(now.date(), datetime.strptime("09:25", "%H:%M").time())
            elif datetime.strptime("11:35", "%H:%M").time() <= now.time() < datetime.strptime("12:55", "%H:%M").time():
                # 等待到下午开盘
                target = datetime.combine(now.date(), datetime.strptime("12:55", "%H:%M").time())
            else:
                # 等待到明天开盘
                tomorrow = now.date() + timedelta(days=1)
                target = datetime.combine(tomorrow, datetime.strptime("09:25", "%H:%M").time())

            wait_seconds = (target - now).total_seconds()

            if wait_seconds > 0:
                logger.info(f"等待 {wait_seconds // 3600:.0f}小时{wait_seconds % 3600 // 60:.0f}分钟 至交易时间")
                time.sleep(min(wait_seconds, 3600))  # 最多等待1小时

    def start(self):
        """启动调度器"""
        self.is_running = True
        logger.info("MySQL量化调度器启动")

        try:
            self.schedule_analysis()
        except KeyboardInterrupt:
            logger.info("用户中断调度器")
        except Exception as e:
            logger.error(f"调度器运行异常: {e}")
        finally:
            self.stop()

    def stop(self):
        """停止调度器"""
        self.is_running = False
        logger.info("MySQL量化调度器停止")

        # 清理schedule任务
        schedule.clear()


# ===== 主程序与配置 =====
def get_mysql_config():
    """获取MySQL配置"""
    print("=" * 60)
    print("MySQL数据库配置")
    print("=" * 60)

    config = {
        'host': 'localhost',
        'user': 'guofeng',
        'password': "gfadm123.",
        'database': 'lianghua',
        'port': 3306,
        'pool_size': 15  # 增加连接池大小以支持多线程
    }

    return config


def get_qq_email_config():
    """获取QQ邮箱配置"""
    print("=" * 60)
    print("QQ邮箱配置")
    print("=" * 60)

    config = {
        'smtp_server': 'smtp.qq.com',
        'smtp_port': 465,
        'from_addr': "957590657@qq.com",
        'password': "pgxofqaiceajbedd",
        'to_addr': "957590657@qq.com,wang_kunda@126.com,1725941920@qq.com"
    }

    # 如果没有指定接收地址，默认发送给自己
    if not config['to_addr']:
        config['to_addr'] = config['from_addr']

    return config


def test_mysql_connection():
    """测试MySQL连接"""
    print("测试MySQL数据库连接...")

    mysql_config = get_mysql_config()

    try:
        # 测试连接
        connection = mysql.connector.connect(
            host=mysql_config['host'],
            user=mysql_config['user'],
            password=mysql_config['password'],
            database=mysql_config['database'],
            port=mysql_config['port']
        )

        if connection.is_connected():
            print(f"✅ MySQL连接成功! 数据库: {mysql_config['database']}")

            connection.close()

            return mysql_config

    except Error as e:
        print(f"❌ MySQL连接失败: {e}")
    return None


def main():
    """主程序"""
    print("=" * 60)
    print("A股量化定时分析系统 (MySQL版) - 多线程优化版")
    print("=" * 60)

    # 测试并获取MySQL配置
    mysql_config = test_mysql_connection()
    if not mysql_config:
        print("MySQL配置失败，程序退出")
        return

    # 获取邮箱配置
    email_config = get_qq_email_config()

    # 系统配置
    config = {
        # MySQL配置
        'mysql_config': mysql_config,

        # 监控股票池 - 可以扩展为大量股票
        'stock_pool': ['600795', '002186', '601318',  '000572', '003016', '003816',
                       '600578', '601138', '002050', '002261', '603690', '000158', '002236', '600584', '600143',
                       '002682', '600515', '600340', '603993', '600711', '002558', '603130', '603610', '000878',
                       '601606', '605178', '603799', '000543', '002126', '605188', '600103', '601069', '002153',
                       '600004', '601212', '002600', '000721', '002738', '002570', '002250', '000685', '600089',
                       '000725', '001317', '000063', '000831', '000547', '000959', '002196', '603881', '002549',
                       '601991', '600363', '603008', '600011', '000610', '600754', '601012', '002709', '000407',
                       '600868', '002251', '603122', '603686', '000592', '002714', '600745', '000630', '600570',
                       '601888', '002077', '002049', '002156', '600887', '002241', '000977', '600118', '002624',
                       '600869', '600884', '002312', '603906', '600938', '601857', '002056', '600655', '600156',
                       '002151', '601600', '002463', '601611', '002466',  '600111', '002240', '600362',
                        '603011', '002036', '600348', '002042','600740','000937','000758','600736','600064',
                        '600125','600973','600590','002465','002519'
                       ],
                    #    ['600795', '002186', '601127', '601318', '601398', '601838', '000572', '003016', '003816',
                    #    '600578', '601138', '002050', '002261', '603690', '000158', '002236', '600584', '600143',
                    #    '002682', '600515', '600340', '603993', '600711', '002558', '603130', '603610', '000878',
                    #    '601606', '605178', '603799', '000543', '002126', '605188', '600103', '601069', '002153',
                    #    '600004', '601212', '002600', '000721', '002738', '002570', '002250', '000685', '600089',
                    #    '000725', '001317', '000063', '000831', '000547', '000959', '002196', '603881', '002549',
                    #    '601991', '600363', '603008', '600011', '000610',  '601012', '002709', '000407',
                    #    '600868', '002251', '603122', '603686', '000592', '002714', '600745', '000630', '600570',
                    #    '601888', '002077', '002049', '002156', '600887', '002241', '000977', '600118', '002624',
                    #    '600869', '600884', '002312', '603906', '600938', '601857', '002056', '600655', '600156',
                    #    '002151', '601600', '002463', '601611', '002466', '600406', '600111', '002240', '600362',
                    #    '600756', '603011', '002036', '600348', '002042','000937','000758','601728','600064','600736',
                    #    '600973','600125'
                    #    ],

        # 分析间隔（分钟）
        'analysis_interval': 10,  # 每10分钟分析一次

        # 是否只在交易时间运行
        'trading_hours_only': True,

        # 邮箱配置
        'email_config': email_config,

        # 多线程配置
        'max_workers': 10,  # 线程池大小，根据CPU核心数和网络带宽调整
        'request_delay': 0.6  # 请求延迟，避免被封IP
    }

    print("\n系统配置:")
    print(f"- 数据库: {mysql_config['database']} @ {mysql_config['host']}:{mysql_config['port']}")
    print(f"- 监控股票: {len(config['stock_pool'])} 只")
    print(f"- 分析间隔: 每 {config['analysis_interval']} 分钟")
    print(f"- 交易时间运行: {'是' if config['trading_hours_only'] else '否'}")
    print(f"- 邮件接收: {config['email_config']['to_addr']}")
    print(f"- 多线程配置: {config['max_workers']} 个线程")
    print(f"- 请求延迟: {config['request_delay']} 秒")

    print("\n" + "=" * 60)
    print("系统启动中...")
    print("=" * 60)

    try:
        # 创建调度器
        scheduler = QuantMySQLScheduler(config)

        # 启动调度器
        scheduler.start()
    except KeyboardInterrupt:
        print("\n用户中断程序")
    except Exception as e:
        print(f"\n程序运行异常: {e}")
        import traceback
        traceback.print_exc()


def test_single_run():
    """测试单次运行"""
    print("测试单次运行...")

    # 获取配置
    mysql_config = {
        'host': 'localhost',
        'user': 'guofeng',
        'password': "gfadm123.",
        'database': 'lianghua',
        'port': 3306,
        'pool_size': 15
    }

    email_config = {
        'smtp_server': 'smtp.qq.com',
        'smtp_port': 465,
        'from_addr': "957590657@qq.com",
        'password': "pgxofqaiceajbedd",
        'to_addr': "957590657@qq.com,wang_kunda@126.com"
    }

    config = {
        'mysql_config': mysql_config,
        'stock_pool': ['600795', '002186', '601127', '601318', '601398', '601838', '000572', '003016', '003816',
                       '600578', '601138', '002050', '002261', '603690', '000158', '002236', '600584', '600143',
                       '002682', '600515', '600340', '603993', '600711', '002558', '603130', '603610', '000878',
                       '601606', '605178', '603799', '000543', '002126', '605188', '600103', '601069', '002153',
                       '600004', '601212', '002600', '000721', '002738', '002570', '002250', '000685', '600089',
                       '000725', '001317', '000063', '000831', '000547', '000959', '002196', '603881', '002549',
                       '601991', '600363', '603008', '600011', '000610',  '601012', '002709', '000407',
                       '600868', '002251', '603122', '603686', '000592', '002714', '600745', '000630', '600570',
                       '601888', '002077', '002049', '002156', '600887', '002241', '000977', '600118', '002624',
                       '600869', '600884', '002312', '603906', '600938', '601857', '002056', '600655', '600156',
                       '002151', '601600', '002463', '601611', '002466', '600406', '600111', '002240', '600362',
                       '600756', '603011', '002036', '600348', '002042','000937','000758','601728','600064','600736',
                       '600973','600125'
                       ],
        'analysis_interval': 30,
        'trading_hours_only': False,
        'email_config': email_config,
        'max_workers': 10,
        'request_delay': 0.6
    }

    try:
        scheduler = QuantMySQLScheduler(config)
        print(f"开始测试多线程分析 {len(config['stock_pool'])} 只股票...")
        results = scheduler.run_analysis_task()

        if results:
            print(f"\n✅ 测试完成! 分析了 {len(results)} 只股票")
            successful = sum(1 for r in results.values() if 'success' in r)
            print(f"成功分析: {successful} 只，失败: {len(results) - successful} 只")
            print("请检查您的邮箱是否收到报告")
        else:
            print("\n❌ 测试失败")

    except Exception as e:
        print(f"\n❌ 测试异常: {e}")
        import traceback
        traceback.print_exc()


def performance_test():
    """性能测试"""
    print("性能测试...")

    mysql_config = get_mysql_config()

    # 测试不同线程数下的性能
    test_cases = [
        {'workers': 5, 'stocks': 20, 'name': '5线程20只股票'},
        {'workers': 10, 'stocks': 20, 'name': '10线程20只股票'},
        {'workers': 15, 'stocks': 20, 'name': '15线程20只股票'},
    ]

    for test_case in test_cases:
        print(f"\n测试 {test_case['name']}...")

        config = {
            'mysql_config': mysql_config,
            'stock_pool': [f'600{800 + i}' for i in range(test_case['stocks'])],
            'analysis_interval': 30,
            'trading_hours_only': False,
            'email_config': None,  # 不发送邮件
            'max_workers': test_case['workers'],
            'request_delay': 0.6
        }

        try:
            scheduler = QuantMySQLScheduler(config)
            start_time = time.time()
            results = scheduler.run_analysis_task()
            elapsed_time = time.time() - start_time

            if results:
                successful = sum(1 for r in results.values() if 'success' in r)
                print(f"✅ {test_case['name']} 完成")
                print(f"   耗时: {elapsed_time:.1f}秒")
                print(f"   平均每只股票: {elapsed_time / len(results):.2f}秒")
                print(f"   成功率: {successful}/{len(results)} ({successful / len(results) * 100:.1f}%)")
            else:
                print(f"❌ {test_case['name']} 失败")

        except Exception as e:
            print(f"❌ {test_case['name']} 异常: {e}")


def database_status():
    """查看数据库状态"""
    print("查看数据库状态...")

    mysql_config = get_mysql_config()

    try:
        db = MySQLDatabase(mysql_config)

        # 获取表信息
        tables_query = """
                       SELECT TABLE_NAME,
                              TABLE_ROWS,
                              DATA_LENGTH,
                              INDEX_LENGTH,
                              CREATE_TIME,
                              UPDATE_TIME
                       FROM INFORMATION_SCHEMA.TABLES
                       WHERE TABLE_SCHEMA = %s
                       ORDER BY TABLE_NAME \
                       """

        tables = db.execute_query(tables_query, (mysql_config['database'],))

        if tables:
            print(f"\n数据库: {mysql_config['database']}")
            print("-" * 80)
            print(f"{'表名':<20} {'行数':<10} {'数据大小':<12} {'索引大小':<12} {'创建时间':<20}")
            print("-" * 80)

            for table in tables:
                data_size = f"{int(table['DATA_LENGTH'] or 0) / 1024 / 1024:.2f} MB"
                index_size = f"{int(table['INDEX_LENGTH'] or 0) / 1024 / 1024:.2f} MB"
                print(
                    f"{table['TABLE_NAME']:<20} {table['TABLE_ROWS']:<10} {data_size:<12} {index_size:<12} {str(table['CREATE_TIME'])[:19]:<20}")

            print("-" * 80)

            # 查看最新分析结果
            print(f"\n最新分析结果:")
            recent_results = db.get_recent_analysis(limit=5)

            for result in recent_results:
                print(f"{result['timestamp']} - {result['stock_name']}({result['stock_code']}): "
                      f"¥{result['price']:.2f} {result['change_pct']:+.2f}% "
                      f"[评分:{result['tech_score']} 信号:{result['signall']}]")

        else:
            print("数据库中没有表")

    except Exception as e:
        print(f"查看数据库状态失败: {e}")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        if sys.argv[1] == 'test':
            test_single_run()
        elif sys.argv[1] == 'performance':
            performance_test()
        elif sys.argv[1] == 'status':
            database_status()
        elif sys.argv[1] == 'help':
            print("用法:")
            print("  python quant_mysql.py               # 启动完整系统")
            print("  python quant_mysql.py test          # 测试单次运行")
            print("  python quant_mysql.py performance   # 性能测试")
            print("  python quant_mysql.py status        # 查看数据库状态")
            print("  python quant_mysql.py help          # 显示帮助")
    else:
        main()
