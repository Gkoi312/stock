# src/data_fetcher.py
import logging
import requests
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, Optional

logger = logging.getLogger(__name__)


def get_realtime_data(stock_code: str, session: requests.Session) -> Optional[Dict]:
    """获取实时数据"""
    try:
        market = 'sh' if stock_code.startswith('6') else 'sz'
        url = f"http://qt.gtimg.cn/q={market}{stock_code}"
        response = session.get(url, timeout=10)
        response.encoding = 'gbk'
        data = response.text

        if '~' in data:
            parts = data.split('~')
            if len(parts) > 30:
                price = float(parts[3]) if parts[3] else 0.0
                prev_close = float(parts[4]) if parts[4] else 0.0
                change_pct = round((price - prev_close) / prev_close * 100, 2) if prev_close else 0.0
                return {
                    'code': stock_code,
                    'name': parts[1],
                    'price': price,
                    'prev_close': prev_close,
                    'change_pct': change_pct,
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


def get_historical_data_from_eastmoney(stock_code: str, days: int, session: requests.Session) -> pd.DataFrame:
    """从东方财富获取历史数据"""
    try:
        secid = f"1.{stock_code}" if stock_code.startswith('6') else f"0.{stock_code}"
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)

        url = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
        params = {
            'secid': secid,
            'klt': 101,
            'fqt': 1,
            'beg': start_date.strftime('%Y%m%d'),
            'end': end_date.strftime('%Y%m%d'),
            'lmt': 1000,
            'fields1': 'f1,f2,f3,f4,f5,f6',
            'fields2': 'f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61'
        }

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
                        }
                        records.append(record)
                    except (ValueError, IndexError) as e:
                        logger.warning(f"解析数据失败: {kline}, 错误: {e}")
                        continue

            if records:
                df = pd.DataFrame(records)
                df.set_index('date', inplace=True)
                df.sort_index(inplace=True)
                df = df[['open', 'high', 'low', 'close', 'volume']].copy()
                logger.info(f"成功从东方财富获取{stock_code}历史数据: {len(df)}条记录")
                return df

        logger.warning(f"东方财富接口返回数据格式异常: {stock_code}")

    except Exception as e:
        logger.error(f"从东方财富获取{stock_code}历史数据失败: {e}")

    return pd.DataFrame()

#从东方财富网获取股票的板块信息。
#def get_stock_sector(stock_code: str)
    