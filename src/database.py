# src/database.py
import logging
import json
from decimal import Decimal
import pandas as pd
from datetime import datetime
from mysql.connector import pooling, Error
from typing import Dict, List, Any

logger = logging.getLogger(__name__)
"""不允许增量代码，未来将逐步废弃此方法"""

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
                host=self.config.get('host', 'rm-0jl98hdmzgqk7k75uno.mysql.rds.aliyuncs.com'),
                user=self.config.get('user', 'goofing'),
                password=self.config.get('password', 'gfadm123!'),
                database=self.config.get('database', 'lianghua'),
                port=self.config.get('port', 3306),
                charset='utf8mb4',
                autocommit=True
            )
            logger.info(f"MySQL连接池初始化成功,数据库: {self.config.get('database')}")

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

    def execute_insert(self, query: str, params: tuple = None) -> int:
        """执行插入并返回自增ID"""
        connection = self.get_connection()
        cursor = connection.cursor()
        try:
            cursor.execute(query, params or ())
            connection.commit()
            return cursor.lastrowid
        except Error as e:
            connection.rollback()
            logger.error(f"插入执行失败: {e}\n查询: {query}")
            raise
        finally:
            cursor.close()
            connection.close()

    def save_market_analysis_report(self, market_data: Dict) -> int:
        """
        保存 AI 市场分析报告及其个股详情
        :param market_data: 包含 market_analysis, hot_topics, bad_topics, stock_details 的字典
        """
        # 1. 插入主报告表
        report_query = """
            INSERT INTO market_analysis_reports 
            (market_summary, hot_topics, bad_topics) 
            VALUES (%s, %s, %s)
        """
        report_params = (
            market_data.get('market_analysis', ''),
            json.dumps(market_data.get('hot_topics', []), ensure_ascii=False),
            json.dumps(market_data.get('bad_topics', []), ensure_ascii=False)
        )
        
        report_id = self.execute_insert(report_query, report_params)
        
        # 2. 批量插入个股详情表
        stock_details = market_data.get('stock_details', [])
        if stock_details:
            detail_query = """
                INSERT INTO stock_analysis_details 
                (report_id, stock_code, stock_name, price, recommendation, tp, sl, reason) 
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """
            detail_params = []
            for item in stock_details:
                detail_params.append((
                    report_id,
                    item.get('code'),
                    item.get('name'),
                    item.get('price'),
                    item.get('recommendation'),
                    item.get('tp'),
                    item.get('sl'),
                    item.get('reason')
                ))
            
            self.execute_update(detail_query, detail_params, many=True)
            
        logger.info(f"✅ 成功持久化 AI 分析报告，ID: {report_id}, 包含 {len(stock_details)} 只个股详情")
        return report_id

    def save_individual_stock_analysis(self, stock_data: Dict) -> int:
        """
        保存单只股票的 AI 深度分析结果
        :param stock_data: 包含 name, code, price, recommendation, tp, sl, reason 的字典
        """
        query = """
            INSERT INTO individual_stock_ai_analysis
            (stock_code, stock_name, price, recommendation, tp, sl, reason)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """
        params = (
            stock_data.get('code'),
            stock_data.get('name'),
            stock_data.get('price'),
            stock_data.get('recommendation'),
            stock_data.get('tp'),
            stock_data.get('sl'),
            stock_data.get('reason')
        )
        
        analysis_id = self.execute_insert(query, params)
        logger.info(f"✅ 成功持久化单股分析结果，ID: {analysis_id}, 股票: {stock_data.get('code')}")
        return analysis_id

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

        return self.execute_update(query, params_list, many=True)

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
        """获取股票技术指标历史（按行数 LIMIT，取最近 days 条）"""
        query = '''
                SELECT calc_date, open, high, low, close, volume, ma5, ma10, ma20, ma60, rsi, macd, boll_upper, boll_middle, boll_lower, atr
                FROM technical_indicators
                WHERE stock_code = %s
                ORDER BY calc_date DESC
                LIMIT %s
                '''

        results = self.execute_query(query, (stock_code, days))

        if results:
            df = pd.DataFrame(results)
            df['calc_date'] = pd.to_datetime(df['calc_date'])
            df.set_index('calc_date', inplace=True)
            df.sort_index(inplace=True)  # DESC 查出来倒序，还原为升序
            return df

        return pd.DataFrame()
    
    def get_stock_indicators_history_list(self, stock_code: str, days: int = 365) -> List[Dict]:
        """获取股票技术指标历史-返回列表"""
        query = '''
                SELECT calc_date, open, high, low, close, volume, ma5, ma10, ma20, ma60, rsi, macd, boll_upper, boll_middle, boll_lower, atr
                FROM technical_indicators
                WHERE stock_code = %s
                  AND calc_date >= DATE_SUB(CURDATE()
                    , INTERVAL %s DAY)
                ORDER BY calc_date
                '''

        results = self.execute_query(query, (stock_code, days))

        if not results:
            return []
        return results 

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
    def get_stocks_moitored_status_by_stock_code(self, stock_code: str) -> List[Dict]:
        """获取所有监控股票的状态，返回格式 [{'stock_code': '600519', 'status': 'active'}, ...]"""
        query = "SELECT stock_code, status FROM monitored_stocks WHERE stock_code = %s "
        try:
            results = self.execute_query(query, (stock_code,))
            return results if results else []
        except Exception as e:
            logger.error(f"从数据库获取监控股票状态失败: {e}")
            return []


    def get_monitored_stocks_name(self) -> List[str]:
        """从数据库获取所有监控中的股票代码"""
        query = "SELECT stock_code ,stock_name FROM monitored_stocks WHERE status = 'active'"
        try:
            results = self.execute_query(query)
            if results:
                return [(row['stock_code'], row['stock_name']) for row in results]
            return []
        except Exception as e:
            logger.error(f"从数据库获取监控股票列表失败: {e}")
            return []
    def get_latest_analysis_results(self) -> List[Dict]:
        """获取每只股票的最新分析结果（含所属板块名称）"""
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

            if results:
                codes = [r['stock_code'] for r in results]
                placeholders = ','.join(['%s'] * len(codes))
                sector_query = f"""
                    SELECT stock_code, GROUP_CONCAT(sector_name SEPARATOR ',') AS sector_names
                    FROM stock_sector_mapping
                    WHERE stock_code IN ({placeholders})
                    GROUP BY stock_code
                """
                sector_rows = self.execute_query(sector_query, tuple(codes))
                sector_map = {r['stock_code']: r['sector_names'] for r in sector_rows}
                for row in results:
                    row['sector_names'] = sector_map.get(row['stock_code'], '')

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
    

    def get_analysis_by_code_list(self, stock_codes: List[str]) -> List[Dict]:
        """
        根据传入的股票代码列表，获取每只股票对应的最新一条分析结果
        """
        if not stock_codes:
            return []

         # 使用 JOIN 构造占位符，例如: %s, %s, %s
        placeholders = ', '.join(['%s'] * len(stock_codes))
    
        query = f"""
         WITH ranked_results AS (
            SELECT
                ar.*,
                ROW_NUMBER() OVER(PARTITION BY stock_code ORDER BY timestamp DESC) as rn
            FROM analysis_results ar
            WHERE stock_code IN ({placeholders})
        )
        SELECT * FROM ranked_results WHERE rn = 1
        """
    
        try:
        # 执行查询，将列表转为元组作为参数传入以防止 SQL 注入
            results = self.execute_query(query, tuple(stock_codes))
        
            for row in results:
                # 格式化时间戳，确保可以被 JSON 序列化
                if row.get('timestamp'):
                    row['timestamp'] = row['timestamp'].strftime('%Y-%m-%d %H:%M:%S')
            
            # 移除窗口函数生成的临时列
                row.pop('rn', None)
            
            return results
        except Exception as e:
            logger.error(f"批量获取股票分析结果失败: {e}")
        return []

    def get_analysis_with_sectors_by_code_list(self, stock_codes: List[str]) -> List[Dict]:
        """
        根据传入的股票代码列表，获取每只股票对应的最新一条分析结果，并附带所属板块名称
        """
        if not stock_codes:
            return []

        placeholders = ', '.join(['%s'] * len(stock_codes))

        query = f"""
            WITH ranked_results AS (
                SELECT
                    ar.*,
                    ROW_NUMBER() OVER(PARTITION BY ar.stock_code ORDER BY ar.timestamp DESC) as rn
                FROM
                    analysis_results ar
                WHERE
                    ar.stock_code IN ({placeholders})
            )
            SELECT
                r.*,
                GROUP_CONCAT(ssm.sector_name SEPARATOR ',') AS sector_names
            FROM
                ranked_results r
            LEFT JOIN
                stock_sector_mapping ssm ON r.stock_code = ssm.stock_code
            WHERE
                r.rn = 1
            GROUP BY
                r.id, r.timestamp, r.stock_code, r.stock_name, r.price, r.change_pct,
                r.tech_score, r.signall, r.position, r.risk_level, r.indicators_json, r.rn
        """

        try:
            results = self.execute_query(query, tuple(stock_codes))

            for row in results:
                if row.get('timestamp'):
                    row['timestamp'] = row['timestamp'].strftime('%Y-%m-%d %H:%M:%S')
                row.pop('rn', None)

            return results
        except Exception as e:
            logger.error(f"批量获取含板块的股票分析结果失败: {e}")
            return []
    
    def get_latest_analysis_by_sector_name(self, sector_name: str, limit: int = 10) -> List[Dict]:
        """查询指定板块下各股票的最新一条分析结论（模糊匹配板块名称）。"""
        query = """
            SELECT ar.stock_code, ar.stock_name, ar.price, ar.change_pct,
                   ar.signall, ar.tech_score, ar.position, ar.risk_level,
                   ar.indicators_json, ar.timestamp
            FROM analysis_results ar
            JOIN stock_sector_mapping ssm
                ON ar.stock_code COLLATE utf8mb4_unicode_ci = ssm.stock_code COLLATE utf8mb4_unicode_ci
            JOIN (
                SELECT stock_code, MAX(timestamp) AS max_ts
                FROM analysis_results GROUP BY stock_code
            ) latest ON ar.stock_code = latest.stock_code AND ar.timestamp = latest.max_ts
            WHERE ssm.sector_name LIKE %s
            ORDER BY ar.timestamp DESC
            LIMIT %s
        """
        try:
            results = self.execute_query(query, (f"%{sector_name}%", limit))
            for row in results:
                if row.get("timestamp"):
                    row["timestamp"] = row["timestamp"].strftime("%Y-%m-%d %H:%M:%S")
            return results
        except Exception as e:
            logger.error(f"按板块查询分析结果失败 [{sector_name}]: {e}")
            return []

    def get_all_sector_names(self) -> List[str]:
        """获取数据库中所有不重复的板块名称，按名称排序。"""
        query = "SELECT DISTINCT sector_name FROM stock_sector_mapping ORDER BY sector_name"
        try:
            results = self.execute_query(query)
            return [r["sector_name"] for r in results]
        except Exception as e:
            logger.error(f"获取板块名称列表失败: {e}")
            return []

    def get_stocks_by_sector(self, sector_identifier: str, by_name: bool = False) -> List[Dict]:
        """
        1. 根据板块获取板块下的所有股票
        :param sector_identifier: 板块代码 (如 'BK0123') 或 板块名称 (如 '人工智能')
        :param by_name: 是否按名称查询，默认为 False (按代码查询)
        """
        column = "sector_name" if by_name else "sector_code"
        query = f"""
            SELECT stock_code, is_core_member 
            FROM stock_sector_mapping 
            WHERE {column} = %s
        """
        try:
            return self.execute_query(query, (sector_identifier,))
        except Exception as e:
            logger.error(f"根据板块获取股票失败 [{sector_identifier}]: {e}")
            return []
        
    def get_stocks_by_sectors_code(self, sectors: List[str]) -> List[Dict]:
        if not sectors:
            return []
        placeholders = ",".join(["%s"] * len(sectors))
        query = f"""
        SELECT stock_code, stock_name FROM stock_sector_mapping
        WHERE sector_code IN ({placeholders})
        """
        return self.execute_query(query, tuple(sectors))

    def get_sectors_by_stock(self, stock_code: str) -> List[Dict]:
        """
        2. 根据股票获取所属板块
        :param stock_code: 股票代码 (如 '600519')
        """
        query = """
            SELECT sector_code, sector_name, is_core_member 
            FROM stock_sector_mapping 
            WHERE stock_code = %s
        """
        try:
            return self.execute_query(query, (stock_code,))
        except Exception as e:
            logger.error(f"根据股票获取所属板块失败 [{stock_code}]: {e}")
            return []

    def get_all_sectors_with_stocks(self) -> List[Dict]:
        """
        3. 获取全量的板块以及每个板块对应的股票代码 (通用 List[Dict] 格式)
        返回格式: [ {'sector_name': '板块A', 'stock_code': '代码1'}, {'sector_name': '板块A', 'stock_code': '代码2'}, ... ]
        """
        query = """
        SELECT sector_name, stock_code,stock_name 
        FROM stock_sector_mapping 
        ORDER BY sector_name
        """
        try:
            # 直接返回执行查询后的原始列表
            # 假设 execute_query 返回的是 List[Dict] (如使用 DictCursor)
             return self.execute_query(query)
        except Exception as e:
            logger.error(f"获取全量板块及股票映射失败: {e}")
        return []
    
    def insert_stock_sector_mapping(self, sector_name: str, sector_code: str, stock_code: str, stock_name: str, is_core_member: bool) -> int:
        """
        插入板块与股票的映射关系
        :param sector_name: 板块名称
        :param sector_code: 板块代码
        :param stock_code: 股票代码
        :param stock_name: 股票名称
        :param is_core_member: 是否为核心成分股
        """
        query = '''
                INSERT INTO stock_sector_mapping
                (sector_name, sector_code, stock_code, stock_name, is_core_member,timestamp)
                VALUES (%s, %s, %s, %s, %s, NOW())
                ON DUPLICATE KEY UPDATE
                    is_core_member = VALUES(is_core_member)
                '''

        params = (
            sector_name,
            sector_code,
            stock_code,
            stock_name,
            is_core_member
        )

        return self.execute_update(query, params)
    def insert_stock_sector_mappings_batch(self, mappings: List[Dict]) -> int:
        """
        批量插入板块与股票的映射关系
        :param mappings: 板块与股票映射关系列表，每个元素为包含 sector_name, sector_code, stock_code, stock_name, is_core_member 的字典
        """
        if not mappings:
            return 0

        query = '''
                INSERT INTO stock_sector_mapping
                (sector_name, sector_code, stock_code, stock_name, is_core_member,created_at)
                VALUES (%s, %s, %s, %s, %s, NOW())
                ON DUPLICATE KEY UPDATE
                    is_core_member = VALUES(is_core_member)
                '''

        params_list = []
        for mapping in mappings:
            params_list.append((
                mapping['sector_name'],
                mapping['sector_code'],
                mapping['stock_code'],
                mapping['stock_name'],
                mapping['is_core_member']
            ))

        return self.execute_update(query, params=params_list, many=True)

    def update_stock_sector(self, stock_code: str, stock_name: str, sector_name: str, sector_code: str = '') -> bool:
        """更新某股票的板块名称，无记录时插入新行。"""
        try:
            rows = self.execute_update(
                "UPDATE stock_sector_mapping SET sector_name = %s, sector_code = %s WHERE stock_code = %s",
                (sector_name, sector_code, stock_code)
            )
            if rows == 0:
                self.insert_stock_sector_mappings_batch([{
                    "stock_code": stock_code,
                    "stock_name": stock_name,
                    "sector_name": sector_name,
                    "sector_code": sector_code,
                    "is_core_member": False,
                }])
            return True
        except Exception as e:
            logger.error(f"更新板块映射失败 [{stock_code}]: {e}")
            return False

    # ==================== 博主管理 ====================

    def get_all_blog_sources(self) -> List[Dict]:
        """获取所有博主来源"""
        return self.execute_query(
            "SELECT id, name, url, platform, is_active, created_at FROM blog_sources ORDER BY created_at DESC"
        )

    def add_blog_source(self, name: str, url: str, platform: str) -> int:
        """新增博主来源，返回新 id"""
        return self.execute_insert(
            "INSERT INTO blog_sources (name, url, platform) VALUES (%s, %s, %s)",
            (name, url, platform)
        )

    def update_blog_source(self, source_id: int, name: str, url: str, platform: str, is_active: int) -> int:
        """更新博主来源"""
        return self.execute_update(
            "UPDATE blog_sources SET name=%s, url=%s, platform=%s, is_active=%s WHERE id=%s",
            (name, url, platform, is_active, source_id)
        )

    def deactivate_blog_source_on_error(self, source_id: int, error_msg: str):
        """拉取持续失败后停用博主并记录错误原因"""
        self.execute_update(
            "UPDATE blog_sources SET is_active=0, last_error=%s, last_error_at=NOW() WHERE id=%s",
            (error_msg[:500], source_id)
        )

    def delete_blog_source(self, source_id: int) -> int:
        """删除博主来源（及其博文）"""
        self.execute_update("DELETE FROM blog_posts WHERE source_id=%s", (source_id,))
        return self.execute_update("DELETE FROM blog_sources WHERE id=%s", (source_id,))

    def get_existing_post_ids(self, source_id: int) -> set:
        """获取某博主已存入的所有 post_id，用于去重"""
        rows = self.execute_query(
            "SELECT post_id FROM blog_posts WHERE source_id=%s", (source_id,)
        )
        return {row['post_id'] for row in rows}

    def insert_blog_post(self, source_id: int, post_id: str, content: str, post_date) -> int:
        """插入新博文（忽略重复）"""
        return self.execute_insert(
            """INSERT IGNORE INTO blog_posts (source_id, post_id, content, post_date)
               VALUES (%s, %s, %s, %s)""",
            (source_id, post_id, content, post_date)
        )

    def update_blog_post_ai_content(self, post_db_id: int, ai_content: str):
        """写入 AI 分析结果"""
        self.execute_update(
            "UPDATE blog_posts SET ai_content=%s WHERE id=%s",
            (ai_content, post_db_id)
        )

    def get_latest_blog_posts(self, limit: int = 50) -> List[Dict]:
        """获取最新博文（含博主名和 AI 分析），供前端展示"""
        return self.execute_query(
            """SELECT p.id, s.name, s.platform, p.content, p.ai_content,
                      p.post_date, p.fetched_at
               FROM blog_posts p
               JOIN blog_sources s ON s.id = p.source_id
               ORDER BY p.fetched_at DESC
               LIMIT %s""",
            (limit,)
        )

    def get_analyzed_blog_posts_for_insight(self, limit: int = 5) -> List[Dict]:
        """获取最近已有 AI 分析结果的博文，供 news_collector 与新闻/资金交叉印证"""
        return self.execute_query(
            """SELECT s.name AS blogger, p.ai_content, p.post_date, p.fetched_at
               FROM blog_posts p
               JOIN blog_sources s ON s.id = p.source_id
               WHERE p.ai_content IS NOT NULL AND p.ai_content != ''
               ORDER BY p.fetched_at DESC
               LIMIT %s""",
            (limit,)
        )

    def get_unanalyzed_posts(self) -> List[Dict]:
        """获取未做 AI 分析的博文"""
        return self.execute_query(
            """SELECT p.id, p.source_id, p.content, s.name AS blogger_name
               FROM blog_posts p
               JOIN blog_sources s ON s.id = p.source_id
               WHERE p.ai_content IS NULL OR p.ai_content = ''"""
        )

    def get_stock_daily_analysis(self, stock_code: str, days: int = 5) -> List[Dict]:
        """
        取过去 days 个交易日每天最后一条分析记录。
        往回查 14 个自然日（覆盖节假日缓冲），再 LIMIT days。
        """
        query = """
            WITH daily_last AS (
                SELECT *,
                       DATE(timestamp)  AS trade_date,
                       ROW_NUMBER() OVER (
                           PARTITION BY DATE(timestamp)
                           ORDER BY timestamp DESC
                       ) AS rn
                FROM analysis_results
                WHERE stock_code = %s
                  AND timestamp >= DATE_SUB(CURDATE(), INTERVAL 14 DAY)
            )
            SELECT * FROM daily_last
            WHERE rn = 1
            ORDER BY trade_date DESC
            LIMIT %s
        """
        try:
            results = self.execute_query(query, (stock_code, days))
            for row in results:
                if row.get('timestamp'):
                    row['timestamp'] = row['timestamp'].strftime('%Y-%m-%d %H:%M:%S')
                if row.get('trade_date'):
                    row['trade_date'] = str(row['trade_date'])
                row.pop('rn', None)
            return results
        except Exception as e:
            logger.error(f"获取每日分析历史失败 [{stock_code}]: {e}")
            return []

    def save_ai_analysis_detail(self, analysis_id: int, stock_code: str, detail: Dict) -> int:
        """保存 AI 分析过程详情（新闻分析 / 技术面 / 裁判终裁）"""
        query = """
            INSERT INTO individual_stock_ai_analysis_detail
                (analysis_id, stock_code, news_summary, technical_view, judge_report)
            VALUES (%s, %s, %s, %s, %s)
        """
        params = (
            analysis_id,
            stock_code,
            detail.get('news_summary', ''),
            detail.get('technical_view', ''),
            detail.get('judge_report', ''),
        )
        detail_id = self.execute_insert(query, params)
        # 回写 detail_id 到主表，方便正向关联查询
        self.execute_update(
            "UPDATE individual_stock_ai_analysis SET detail_id = %s WHERE id = %s",
            (detail_id, analysis_id)
        )
        logger.info(f"✅ 保存分析详情成功，detail_id={detail_id}, analysis_id={analysis_id}")
        return detail_id

    def get_ai_analysis_detail(self, analysis_id: int) -> Dict:
        """按 analysis_id 查询分析过程详情"""
        query = """
            SELECT detail_id, analysis_id, stock_code, news_summary, technical_view, judge_report, created_at
            FROM individual_stock_ai_analysis_detail
            WHERE analysis_id = %s
        """
        row = self.execute_query(query, (analysis_id,), fetch_one=True)
        if row and row.get('created_at'):
            row['created_at'] = row['created_at'].strftime('%Y-%m-%d %H:%M:%S')
        return row or {}

    def get_ai_analysis_history(self, stock_code: str = None, page: int = 1, page_size: int = 5) -> Dict:
        """分页查询 individual_stock_ai_analysis，可按股票代码过滤，按 created_at 倒序"""
        offset = (page - 1) * page_size
        try:
            if stock_code:
                total_row = self.execute_query(
                    "SELECT COUNT(*) AS total FROM individual_stock_ai_analysis WHERE stock_code = %s",
                    (stock_code,), fetch_one=True
                )
                rows = self.execute_query(
                    """SELECT id, stock_code, stock_name, price, recommendation, tp, sl, reason, detail_id, created_at
                       FROM individual_stock_ai_analysis
                       WHERE stock_code = %s
                       ORDER BY created_at DESC
                       LIMIT %s OFFSET %s""",
                    (stock_code, page_size, offset)
                )
            else:
                total_row = self.execute_query(
                    "SELECT COUNT(*) AS total FROM individual_stock_ai_analysis",
                    fetch_one=True
                )
                rows = self.execute_query(
                    """SELECT id, stock_code, stock_name, price, recommendation, tp, sl, reason, detail_id, created_at
                       FROM individual_stock_ai_analysis
                       ORDER BY created_at DESC
                       LIMIT %s OFFSET %s""",
                    (page_size, offset)
                )
            total = total_row.get('total', 0) if total_row else 0
            for row in rows:
                if row.get('created_at'):
                    row['created_at'] = row['created_at'].strftime('%Y-%m-%d %H:%M:%S')
            return {'total': total, 'items': rows}
        except Exception as e:
            logger.error(f"分页查询 AI 分析历史失败: {e}")
            return {'total': 0, 'items': []}

    def get_all_sectors(self):
        """3. 获取全量的板块以及每个板块对应的股票代码 (通用 List[Dict] 格式)
        返回格式: [ {'sector_name': '板块A', 'stock_code': '代码1'}, {'sector_name': '板块A', 'stock_code': '代码2'}, ... ]
        """
        query = """
        SELECT sector_name, stock_code,stock_name
        FROM stock_sector_mapping
        ORDER BY sector_name
        """

        return self.execute_query(query)

    # ── Chat Session / Message CRUD ──────────────────────────────────────

    def create_chat_session(self, session_id: str, user_id: int, title: str = '新对话'):
        self.execute_update(
            "INSERT INTO chat_sessions (id, user_id, title) VALUES (%s, %s, %s)",
            (session_id, user_id, title)
        )

    def get_chat_sessions(self, user_id: int) -> List[Dict]:
        rows = self.execute_query(
            "SELECT id, title, created_at, updated_at FROM chat_sessions WHERE user_id = %s ORDER BY updated_at DESC",
            (user_id,)
        ) or []
        for r in rows:
            for k in ('created_at', 'updated_at'):
                if r.get(k):
                    r[k] = r[k].strftime('%Y-%m-%d %H:%M:%S')
        return rows

    def get_chat_session(self, session_id: str, user_id: int) -> Dict:
        return self.execute_query(
            "SELECT * FROM chat_sessions WHERE id = %s AND user_id = %s",
            (session_id, user_id),
            fetch_one=True
        )

    def save_chat_message(self, session_id: str, role: str, content: str):
        self.execute_update(
            "INSERT INTO chat_messages (session_id, role, content) VALUES (%s, %s, %s)",
            (session_id, role, content)
        )
        self.execute_update(
            "UPDATE chat_sessions SET updated_at = NOW() WHERE id = %s",
            (session_id,)
        )

    def get_chat_messages(self, session_id: str) -> List[Dict]:
        return self.execute_query(
            "SELECT role, content FROM chat_messages WHERE session_id = %s ORDER BY created_at",
            (session_id,)
        ) or []

    def update_session_title(self, session_id: str, title: str):
        self.execute_update(
            "UPDATE chat_sessions SET title = %s WHERE id = %s",
            (title, session_id)
        )

    def delete_chat_session(self, session_id: str, user_id: int):
        self.execute_update("DELETE FROM chat_messages WHERE session_id = %s", (session_id,))
        self.execute_update(
            "DELETE FROM chat_sessions WHERE id = %s AND user_id = %s",
            (session_id, user_id)
        )