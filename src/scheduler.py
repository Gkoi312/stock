# src/scheduler.py
import concurrent.futures
import logging
import time
from datetime import date, datetime
from threading import Lock
from typing import Dict, List, Tuple

import baostock as bs
import pandas as pd
import requests
import schedule

from src.data_fetcher import (
    fetch_baostock_batch_item,
    get_historical_data_from_eastmoney,
    get_realtime_data,
)
from src.database import MySQLDatabase
from src.technical_analysis import TechnicalAnalyzer

logger = logging.getLogger(__name__)


class QuantScheduler:
    """量化定时分析调度器"""

    def __init__(self, config: Dict):
        self.config = config
        self.db = MySQLDatabase(config['mysql_config'])
        self.tech_calculator = TechnicalAnalyzer()
        self.stock_pool = []
        self.max_workers = config.get('scheduler_config', {}).get('max_workers', 10)
        self.request_delay = config.get('scheduler_config', {}).get('request_delay', 0.8)

        self.is_running = False
        self.last_run_time = None
        self.analysis_count = 0
        self.charts_lock = Lock()
        self.session_pool = self._init_session_pool()
        self._load_stock_pool()

        logger.info(f"量化调度器初始化完成，加载{len(self.stock_pool)}只股票，使用{self.max_workers}个线程")

    def _init_session_pool(self):
        """初始化会话池"""
        pool = []
        for i in range(self.max_workers):
            session = requests.Session()
            session.headers.update({
                'User-Agent': f'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36_{i}',
            })
            pool.append(session)
        return pool

    def _get_session(self, thread_id: int = 0):
        """获取会话"""
        return self.session_pool[thread_id % len(self.session_pool)]

    def _load_stock_pool(self):
        """从数据库加载股票池"""
        logger.info("正在从数据库加载股票池...")
        self.stock_pool = self.db.get_monitored_stocks()
        logger.info(f"成功加载 {len(self.stock_pool)} 只股票到监控列表。")

    def get_historical_data(self, stock_code: str, days: int = 365, thread_id: int = 0) -> pd.DataFrame:
        """获取 T-1 及以前的历史数据（可安全缓存，不含当天）"""
        from src.cache.redis_client import get_redis
        r = get_redis()
        cache_key = f"hist:{stock_code}:{days}"

        # 1. Redis 命中直接返回
        if r:
            cached = r.get(cache_key)
            if cached:
                try:
                    df = pd.read_json(cached)
                    df.index = pd.to_datetime(df.index)
                    df.sort_index(inplace=True)
                    logger.info(f"线程{thread_id}: Redis缓存命中 {stock_code} ({len(df)}条)")
                    return df
                except Exception:
                    r.delete(cache_key)

        # 2. 查 DB（只取 T-1 及以前，排除今天，保证缓存稳定）
        today_str = datetime.now().strftime('%Y-%m-%d')
        db_data = self.db.get_stock_indicators_history(stock_code, days)
        if not db_data.empty:
            db_data = db_data[db_data.index.strftime('%Y-%m-%d') < today_str]

        if not db_data.empty and len(db_data) >= 60:
            logger.info(f"线程{thread_id}: 从数据库加载{stock_code}历史数据: {len(db_data)}条")
            # TTL 到次日 6 点，避免跨天缓存
            import time as _time
            now = _time.localtime()
            seconds_to_6am = (24 - now.tm_hour + 6) * 3600 - now.tm_min * 60 - now.tm_sec
            if r:
                r.setex(cache_key, seconds_to_6am, db_data.to_json())
            return db_data

        # 3. baostock 兜底
        if getattr(self, '_baostock_active', False):
            logger.info(f"线程{thread_id}: 数据库数据不足，从baostock获取{stock_code}历史数据")
            df = fetch_baostock_batch_item(stock_code, days)
            if not df.empty:
                saved_count = self.db.save_historical_data(stock_code, df)
                logger.info(f"线程{thread_id}: 保存{stock_code}基础数据到数据库: {saved_count}条")
                result = self.db.get_stock_indicators_history(stock_code, days)
                if not result.empty:
                    result = result[result.index.strftime('%Y-%m-%d') < today_str]
                if r and not result.empty:
                    import time as _time
                    now = _time.localtime()
                    seconds_to_6am = (24 - now.tm_hour + 6) * 3600 - now.tm_min * 60 - now.tm_sec
                    r.setex(cache_key, seconds_to_6am, result.to_json())
                return result

        # 4. 降级到东方财富
        logger.info(f"线程{thread_id}: 数据库数据不足，从东方财富获取{stock_code}历史数据")
        eastmoney_data = get_historical_data_from_eastmoney(stock_code, days, self._get_session(thread_id))
        if not eastmoney_data.empty:
            saved_count = self.db.save_historical_data(stock_code, eastmoney_data)
            logger.info(f"线程{thread_id}: 保存{stock_code}基础数据到数据库: {saved_count}条")
            result = self.db.get_stock_indicators_history(stock_code, days)
            if not result.empty:
                result = result[result.index.strftime('%Y-%m-%d') < today_str]
            if r and not result.empty:
                import time as _time
                now = _time.localtime()
                seconds_to_6am = (24 - now.tm_hour + 6) * 3600 - now.tm_min * 60 - now.tm_sec
                r.setex(cache_key, seconds_to_6am, result.to_json())
            return result
        return pd.DataFrame()

    def analyze_single_stock(self, stock_code: str, thread_id: int = 0) -> Tuple[str, Dict]:
        """分析单只股票"""
        try:
            time.sleep(thread_id * self.request_delay)
            realtime = get_realtime_data(stock_code, self._get_session(thread_id))
            if not realtime:
                return stock_code, {'error': '无法获取实时数据'}

            # 1. 拉 T-1 历史数据（命中缓存无 DB 压力）
            today = datetime.now().date()
            history = self.get_historical_data(stock_code, 120, thread_id)
            if history.empty:
                return stock_code, {'error': '无法获取历史数据'}

            # 2. 用今天实时 OHLCV 替换历史数据中的今日行（如有则覆盖，无则追加）
            today_row = pd.DataFrame([{
                'open': realtime['open'], 'high': realtime['high'],
                'low': realtime['low'],  'close': realtime['price'],
                'volume': realtime['volume'],
            }], index=[pd.Timestamp(today)])
            history = history[history.index.date < today]  # 确保剔除今天
            historical = pd.concat([history, today_row])
            historical.sort_index(inplace=True)

            # 3. 同时把今天 OHLCV 持久化到 DB（供 K 线图使用）
            self.db.save_historical_data(stock_code, today_row)

            # 4. 基于完整序列计算技术指标
            indicators = self.tech_calculator.calculate_all(historical)
            if indicators.empty:
                return stock_code, {'error': '无法计算技术指标'}

            latest_indicators = indicators.iloc[-1]
            indicators_dict = {k: (float(v) if not pd.isna(v) else None) for k, v in latest_indicators.items()}
            self.db.save_technical_indicators(stock_code, today, indicators_dict)

            # 4. 基于指标计算量化信号
            signals = self._generate_signals(indicators)
            tech_score = self._calculate_tech_score(latest_indicators, signals)
            trade_signal = self._generate_trade_signal(tech_score)
            risk_level = self._assess_risk(indicators)

            analysis_data = {
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'stock_code': stock_code, 'stock_name': realtime['name'],
                'price': float(realtime['price']), 'change_pct': float(realtime['change_pct']),
                'tech_score': float(tech_score), 'signall': trade_signal,
                'risk_level': risk_level, 'indicators_json': indicators_dict
            }
            self.db.insert_analysis_result(analysis_data)

            if trade_signal in ['STRONG_BUY', 'STRONG_SELL']:
                signal_data = {
                    'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    'stock_code': stock_code, 'signal_type': trade_signal,
                    'signal_strength': '强', 'price': float(realtime['price']),
                    'reason': f'技术评分: {tech_score:.1f}'
                }
                self.db.insert_signal_history(signal_data)

            result = {
                'success': True,
                'stock_info': {
                    'code': stock_code, 'name': realtime['name'], 'price': float(realtime['price']),
                    'change_pct': float(realtime['change_pct']),
                },
                'technical': {
                    'score': float(tech_score), 'signall': trade_signal, 'risk_level': risk_level,
                    'indicators': indicators_dict
                },
                'signals': signals, 'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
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
        latest = indicators_df.iloc[-1].copy()
        signals = []
        ma5, ma10, ma20 = float(latest.get('ma5', 0)), float(latest.get('ma10', 0)), float(latest.get('ma20', 0))
        if ma5 > ma10 > ma20: 
            signals.append('多头排列')
        elif ma5 < ma10 < ma20: 
            signals.append('空头排列')

        rsi = float(latest.get('rsi', 50))
        if rsi > 70: 
            signals.append('RSI超买')
        elif rsi < 30: 
            signals.append('RSI超卖')

        macd, macd_signal = float(latest.get('macd', 0)), float(latest.get('macd_signal', 0))
        if macd > macd_signal: 
            signals.append('MACD金叉')
        elif macd < macd_signal: 
            signals.append('MACD死叉')

        bb_position = float(latest.get('bb_position', 0.5))
        if bb_position > 0.8: 
            signals.append('布林上轨')
        elif bb_position < 0.2: 
            signals.append('布林下轨')
        return signals

    def _calculate_tech_score(self, indicators: pd.Series, signals: List[str]) -> float:
        """计算技术评分"""
        score = 50.0
        rsi = float(indicators.get('rsi', 50))
        if 40 <= rsi <= 60: 
            score += 10
        elif rsi < 30: 
            score += 15
        elif rsi > 70: 
            score -= 10

        if '多头排列' in signals: 
            score += 15
        elif '空头排列' in signals: 
            score -= 10
        if 'MACD金叉' in signals: 
            score += 10
        elif 'MACD死叉' in signals: 
            score -= 10

        bb_position = float(indicators.get('bb_position', 0.5))
        if bb_position < 0.3: 
            score += 10
        elif bb_position > 0.7: 
            score -= 10
        return max(0, min(100, round(score, 1)))

    def _generate_trade_signal(self, tech_score: float) -> str:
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

    def _assess_risk(self, indicators_df: pd.DataFrame) -> str:
        """评估风险等级"""
        latest = indicators_df.iloc[-1]
        atr, price = float(latest.get('atr', 0)), float(latest.get('close', 1))
        volatility = atr / price if price else 0
        if volatility > 0.05: 
            return '高'
        elif volatility > 0.03: 
            return '中'
        else: 
            return '低'

    def run_single_stock(self, stock_code: str):
        """对单只新增股票立即执行一次分析并保存结果。"""
        logger.info(f"[单股分析] 开始: {stock_code}")
        lg = bs.login()
        self._baostock_active = (lg.error_code == '0')
        try:
            code, result = self.analyze_single_stock(stock_code, thread_id=0)
            if result.get("success"):
                logger.info(f"[单股分析] 完成: {stock_code}")
            else:
                logger.warning(f"[单股分析] 失败: {stock_code} -> {result.get('error')}")
        except Exception as e:
            logger.error(f"[单股分析] 异常: {stock_code} -> {e}")
        finally:
            if self._baostock_active:
                bs.logout()
                self._baostock_active = False

    def run_analysis_task(self):
        """执行分析任务"""
        self._load_stock_pool()
        logger.info(f"开始执行第 {self.analysis_count + 1} 次分析任务")
        start_time = time.time()
        all_results= {}

        # baostock 登录一次，整批任务共享
        lg = bs.login()
        self._baostock_active = (lg.error_code == '0')
        if self._baostock_active:
            logger.info("baostock 登录成功，批量查询模式启用")
        else:
            logger.warning(f"baostock 登录失败: {lg.error_msg}，将使用东方财富接口")

        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                future_to_stock = {executor.submit(self.analyze_single_stock, code, i % self.max_workers): code for i, code in enumerate(self.stock_pool)}
                for future in concurrent.futures.as_completed(future_to_stock):
                    stock_code = future_to_stock[future]
                    try:
                        code, result = future.result()
                        all_results[code] = result
                    except Exception as e:
                        logger.error(f"处理{stock_code}结果时出错: {e}")
                        all_results[stock_code] = {'error': str(e)}

            # if all_results:
            #     send_email_report(self.config['email_config'], all_results, charts)

            self.analysis_count += 1
            self.last_run_time = datetime.now()
            elapsed_time = time.time() - start_time
            logger.info(f"分析任务完成，耗时: {elapsed_time:.1f}秒")
        finally:
            if self._baostock_active:
                bs.logout()
                self._baostock_active = False
                logger.info("baostock 已登出")

        ##通知web服务器
        time.sleep(1)
        self.notify_web_server("sucess")

    def notify_web_server(self, data):
        # ⚠️ 注意 URL 的拼接：
        # 服务器地址: http://localhost:5000
        # 路由路径:   /api/internal/notify-analysis-complete
        # 组合起来如下：
        url = "http://8.130.20.115:5000/api/internal/notify-analysis-complete"

        # 设置请求头 (可选，但推荐加上)
        headers = {
            'Content-Type': 'application/json'
        }

        print(f"📡 正在通知 Web 服务器: {url}")

        try:
            # 发送 POST 请求
            # json=data 会自动把字典转成 json 字符串，并设置正确的 Content-Type
            response = requests.post(url, json=data, headers=headers, timeout=5)

            # 检查响应状态码
            if response.status_code == 200:
                print("✅ 通知成功！Web 服务器已接收。")
                # print("服务器返回:", response.json())
            else:
                print(f"❌ 通知失败，状态码: {response.status_code}")
                print("错误信息:", response.text)
                print()

        except requests.exceptions.ConnectionError:
            print("❌ 连接失败：无法连接到 Web 服务器 (可能服务器没启动？)")
        except Exception as e:
            print(f"❌ 发生未知错误: {e}")


    def _is_workday(self, today: date) -> bool:
        """判断是否为交易日：周末直接跳过，工作日调 API 确认是否节假日"""
        if hasattr(self, '_workday_cache') and self._workday_cache.get('date') == today:
            return self._workday_cache['result']

        # 周六周日直接不执行，无需调 API
        if today.weekday() >= 5:
            self._workday_cache = {'date': today, 'result': False}
            return False

        # 工作日调 API 判断是否节假日
        url = f"https://timor.tech/api/holiday/info/{today.strftime('%Y-%m-%d')}"
        headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://timor.tech"}
        try:
            resp = requests.get(url, headers=headers, timeout=5)
            resp.raise_for_status()
            data = resp.json()
            holiday_info = data.get("holiday")
            if holiday_info is None:
                result = True
            else:
                result = not holiday_info.get("holiday", True)
        except Exception as e:
            logger.warning(f"节假日 API 请求失败，工作日默认执行: {e}")
            result = True

        self._workday_cache = {'date': today, 'result': result}
        return result

    def is_trading_hours(self) -> bool:
        """判断是否为交易时间（支持中国节假日和调休）"""
        now = datetime.now()
        if not self._is_workday(now.date()):
            return False
        current_time = now.time()
        morning_start  = datetime.strptime("09:25", "%H:%M").time()
        morning_end    = datetime.strptime("11:35", "%H:%M").time()
        afternoon_start = datetime.strptime("12:55", "%H:%M").time()
        afternoon_end  = datetime.strptime("15:30", "%H:%M").time()
        return (morning_start <= current_time <= morning_end) or (afternoon_start <= current_time <= afternoon_end)

    def _scheduled_task(self):
        """定时任务包装器"""
        if self.config.get('scheduler_config', {}).get('trading_hours_only', True) and not self.is_trading_hours():
            logger.info("当前为非交易时间，跳过分析")
            return
        self.run_analysis_task()

    def _fetch_indices_task(self):
        """定时抓取大盘指数快照（仅交易时间，每30分钟）"""
        if not self.is_trading_hours():
            return
        try:
            from src.application.market.market_application import fetch_and_save_indices
            n = fetch_and_save_indices()
            logger.info(f"大盘指数快照已更新: {n} 条")
        except Exception as e:
            logger.error(f"_fetch_indices_task 失败: {e}")

    def _fetch_news_task(self):
        """定时抓取热点新闻（09:00 / 12:00 / 17:00 / 23:00 精确触发）"""
        try:
            from src.application.news.news_application import news_app
            n = news_app.fetch_and_save()
            logger.info(f"热点新闻已更新: {n} 条")
        except Exception as e:
            logger.error(f"_fetch_news_task 失败: {e}")

    def start(self):
        """启动调度器"""
        self.is_running = True
        logger.info("量化调度器启动")
        interval = self.config.get('scheduler_config', {}).get('analysis_interval', 30)
        schedule.every(interval).minutes.do(self._scheduled_task)
        schedule.every(30).minutes.do(self._fetch_indices_task)
        schedule.every().day.at("09:00").do(self._fetch_news_task)
        schedule.every().day.at("12:00").do(self._fetch_news_task)
        schedule.every().day.at("17:00").do(self._fetch_news_task)
        schedule.every().day.at("23:00").do(self._fetch_news_task)
        self._scheduled_task()
        self._fetch_indices_task()
        while self.is_running:
            schedule.run_pending()
            time.sleep(1)

    def stop(self):
        """停止调度器"""
        self.is_running = False
        logger.info("量化调度器停止")
        schedule.clear()
