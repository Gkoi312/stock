# src/database.py
import logging
import json
from decimal import Decimal
import pandas as pd
from datetime import datetime
from mysql.connector import pooling, Error
from typing import Dict, List, Any

logger = logging.getLogger(__name__)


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
                pool_size=self.config.get('pool_size', 10),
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
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
    

    def insert_analysis_results_batch(self, dataList:List[Dict]) -> int:
        """插入分析结果--批量"""
        if not dataList:
            return 0

        query = '''
                INSERT INTO analysis_results
                (timestamp, stock_code, stock_name, price, change_pct,
                 tech_score, signall, position, risk_level, indicators_json)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                '''
        params_list =[]
        for data in dataList:
            params_list.append((
                data['timestamp'],
                data['stock_code'],
                data['stock_name'],
                data['price'],
                data['change_pct'],
                data['tech_score'],
                data['signall'],
                data.get('position', '待计算'),
                data['risk_level'],
                # 注意：在这里统一做 JSON 序列化
                json.dumps(data['indicators_json'], ensure_ascii=False)
            ))

        return self.execute_update(query, params)

    def insert_signal_history(self, data: Dict) -> int:
        """插入信号历史"""
        query = '''
                INSERT INTO signals_history
                    (timestamp, stock_code, signal_type, signal_strength, price, reason)
                VALUES (%s, %s, %s, %s, %s, %s)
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
                        LIMIT %s
                    '''
            params = (stock_code, limit)
        else:
            query = '''
                    SELECT *
                    FROM analysis_results
                    ORDER BY timestamp DESC
                        LIMIT %s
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
                ORDER BY calc_date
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
                    open = VALUES (open), high = VALUES (high), low = VALUES (low), close = VALUES (close),
                    volume = VALUES (volume), ma5 = VALUES (ma5), ma10 = VALUES (ma10), ma20 = VALUES (ma20),
                    ma60 = VALUES (ma60), rsi = VALUES (rsi), macd = VALUES (macd), macd_signal = VALUES (macd_signal),
                    macd_hist = VALUES (macd_hist), boll_upper = VALUES (boll_upper),
                    boll_middle = VALUES (boll_middle), boll_lower = VALUES (boll_lower), atr = VALUES (atr)
                '''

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

    def get_monitored_stocks(self) -> List[str]:
        """从数据库获取所有监控中的股票代码"""
        query = "SELECT stock_code FROM monitored_stocks WHERE status = 'active'"
        try:
            results = self.execute_query(query)
            if results:
                return [row['stock_code'] for row in results]
            return []
        except Exception as e:
            logger.error(f"从数据库获取监控股票列表失败: {e}")
            return []

    def get_latest_analysis_results(self) -> List[Dict]:
        """获取每只股票的最新分析结果"""
        query = """
            WITH ranked_results AS (
                SELECT
                    ar.*,
                    ROW_NUMBER() OVER(PARTITION BY stock_code ORDER BY timestamp DESC) as rn
                FROM analysis_results ar
                WHERE stock_code IN (SELECT stock_code FROM monitored_stocks WHERE status = 'active')
            )
            SELECT * FROM ranked_results WHERE rn = 1
        """
        try:
            results = self.execute_query(query)
            for row in results:
                row['timestamp'] = row['timestamp'].strftime('%Y-%m-%d %H:%M:%S') if row.get('timestamp') else None
                row.pop('rn', None)
            return results
        except Exception as e:
            logger.error(f"获取最新分析结果失败: {e}")
            return []

    def save_historical_data(self, stock_code: str, historical_data: pd.DataFrame):
        """批量保存历史数据"""
        if historical_data.empty:
            return 0

        query = '''
                INSERT INTO technical_indicators
                    (stock_code, calc_date, open, high, low, close, volume)
                VALUES (%s, %s, %s, %s, %s, %s, %s) ON DUPLICATE KEY
                UPDATE
                    open = VALUES (open), high = VALUES (high), low = VALUES (low),
                    close = VALUES (close), volume = VALUES (volume)
                '''

        data_to_insert = []
        for date, row in historical_data.iterrows():
            if not pd.isna(row.get('close')):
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
