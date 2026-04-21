# src/data_fetcher.py
import logging
import threading
import requests
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, Optional
import akshare as ak

logger = logging.getLogger(__name__)

_baostock_lock = threading.Lock()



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


def _do_baostock_query(stock_code: str, days: int) -> pd.DataFrame:
    """核心查询逻辑，调用前必须已通过 bs.login() 登录"""
    import baostock as bs

    end_date = datetime.now()
    start_date = end_date - timedelta(days=days)

    prefix = 'sh' if stock_code.startswith('6') else 'sz'
    bs_code = f"{prefix}.{stock_code}"

    rs = bs.query_history_k_data_plus(
        bs_code,
        "date,open,high,low,close,volume",
        start_date=start_date.strftime('%Y-%m-%d'),
        end_date=end_date.strftime('%Y-%m-%d'),
        frequency="d",
        adjustflag="3"  # 前复权
    )

    records = []
    while rs.error_code == '0' and rs.next():
        row = rs.get_row_data()
        try:
            records.append({
                'date': pd.to_datetime(row[0]),
                'open':   float(row[1]) if row[1] else None,
                'high':   float(row[2]) if row[2] else None,
                'low':    float(row[3]) if row[3] else None,
                'close':  float(row[4]) if row[4] else None,
                'volume': float(row[5]) if row[5] else None,
            })
        except (ValueError, IndexError):
            continue

    if records:
        df = pd.DataFrame(records).dropna()
        df.set_index('date', inplace=True)
        df.sort_index(inplace=True)
        logger.info(f"baostock 获取 {stock_code} 历史数据成功: {len(df)} 条")
        return df[['open', 'high', 'low', 'close', 'volume']]

    logger.warning(f"baostock 未返回 {stock_code} 的有效数据")
    return pd.DataFrame()


def fetch_baostock_batch_item(stock_code: str, days: int) -> pd.DataFrame:
    """批量模式查询：外部（调度器）已统一登录 baostock，本函数只负责串行查询"""
    with _baostock_lock:
        try:
            return _do_baostock_query(stock_code, days)
        except Exception as e:
            logger.error(f"baostock 查询 {stock_code} 失败: {e}")
            return pd.DataFrame()


def get_historical_data_from_baostock(stock_code: str, days: int) -> pd.DataFrame:
    """独立调用版：自带登录/登出，适合单次使用"""
    import baostock as bs
    with _baostock_lock:
        lg = bs.login()
        if lg.error_code != '0':
            logger.error(f"baostock 登录失败: {lg.error_msg}")
            return pd.DataFrame()
        try:
            return _do_baostock_query(stock_code, days)
        except Exception as e:
            logger.error(f"baostock 获取 {stock_code} 历史数据失败: {e}")
            return pd.DataFrame()
        finally:
            bs.logout()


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
            records = []
            for kline in data['data']['klines']:
                items = kline.split(',')
                if len(items) >= 6:
                    try:
                        records.append({
                            'date': pd.to_datetime(items[0]),
                            'open':   float(items[1]),
                            'close':  float(items[2]),
                            'high':   float(items[3]),
                            'low':    float(items[4]),
                            'volume': float(items[5]),
                        })
                    except (ValueError, IndexError):
                        continue

            if records:
                df = pd.DataFrame(records)
                df.set_index('date', inplace=True)
                df.sort_index(inplace=True)
                logger.info(f"东方财富获取 {stock_code} 历史数据成功: {len(df)} 条")
                return df[['open', 'high', 'low', 'close', 'volume']]

    except Exception as e:
        logger.error(f"东方财富获取 {stock_code} 历史数据失败: {e}")

    return pd.DataFrame()

#从东方财富网获取股票的板块信息。
## 入参： 股票代码
## 返回结果 ： 板块信息字典，包含板块名称、板块代码等；如果获取失败则返回 None。
def get_stock_sector(stock_code: str) -> Optional[Dict[str, str]]:
    """
    从东方财富网获取股票的板块信息。
    :param stock_code: 股票代码
    :return: 板块信息字典，包含板块名称、板块代码；如果获取失败则返回 None。
    """
    try:
        stock_board_concept_name_em_df = ak.stock_individual_info_em(symbol=stock_code)
        print(f"测试板块数据{stock_board_concept_name_em_df}")
        industry_name = stock_board_concept_name_em_df.iloc[7].values[1] if not stock_board_concept_name_em_df.empty else None
        print(f"测试行业名称{industry_name}")
        all_industries = ak.stock_board_industry_name_em()
        target_row = all_industries[all_industries['板块名称'] == industry_name]
        
        if target_row.empty:
            print(f"找到行业名称 '{industry_name}'，但在代码表中未找到对应代码。")
            return None
            
        # 提取代码 (例如 "BK0465")
        sector_code = target_row['板块代码'].values[0]
        print(f"股票 {stock_code} 所属行业: {industry_name}, 代码: {sector_code}")
        if stock_board_concept_name_em_df.empty:
            return None
        return dict(sector_name=industry_name, sector_code=sector_code)
    except Exception as e:
        logger.error(f"获取股票 {stock_code} 的板块信息失败: {e}")
        return None
    #todo

def get_sector_detail(sector_code: str) -> Optional[Dict]:
    """
    获取板块详情,核心行情数据
    :param sector_code: 板块代码
    :return: 板块详情字典
    """
    try:
        df = ak.stock_board_industry_cons_em(sector=sector_code)
        if df.empty:
            logger.warning(f"未找到板块 {sector_code} 的成分股信息")
            return None
        members = df.to_dict(orient='records')
        logger.info(f"成功获取板块 {sector_code} 详情，包含 {len(members)} 支成分股")
        return {
            'sector_code': sector_code,
            'members': members
        }
    except Exception as e:
        logger.error(f"获取板块 {sector_code} 详情失败: {e}")
        return None
    

def get_stock_sector_2(stock_code: str, session: requests.Session = None) -> Optional[Dict[str, str]]:
    """
    获取股票板块信息。session 参数保留以兼容旧调用，不再使用。
    使用 push2delay 子域名 + verify=False 绕过 OpenSSL 3.6 TLS EOF 问题。
    """
    import urllib3 as _urllib3
    _urllib3.disable_warnings(_urllib3.exceptions.InsecureRequestWarning)

    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://quote.eastmoney.com/",
            "Accept": "*/*"
        }

        secid_prefix = "1" if stock_code.startswith("6") else "0"
        secid = f"{secid_prefix}.{stock_code}"

        # push2delay 是东方财富延迟行情节点，和浏览器访问同组服务器，不受 OpenSSL 3.6 EOF 影响
        url = "https://push2delay.eastmoney.com/api/qt/stock/get"
        params = {
            "secid": secid,
            "fields": "f57,f58,f127",
            "invt": "2",
            "fltt": "2"
        }

        last_err = None
        response = None
        for attempt in range(3):
            try:
                response = requests.get(url, params=params, headers=headers, timeout=15, verify=False)
                break
            except Exception as e:
                last_err = e
                if attempt < 2:
                    import time; time.sleep(1)
        if response is None:
            raise last_err
        
        if response.status_code != 200:
            logger.warning(f"请求失败，状态码: {response.status_code}")
            return None

        data_json = response.json()
        
        # 5. 解析数据
        # 浏览器返回的数据结构: {"data": {"f127": "电力行业", ...}}
        if not data_json or "data" not in data_json or not data_json["data"]:
            logger.warning(f"股票 {stock_code} 未返回有效数据")
            return None
            
        industry_name = data_json["data"].get("f127") # 获取行业名称
        stock_name = data_json["data"].get("f58")   # 获取股票名称
        if not industry_name:
            logger.warning(f"股票 {stock_code} 数据中没有行业信息")
            return None

        # ---------------------------------------------------------
        # 下面这部分逻辑不变：拿到了行业名，去查板块代码
        # 注意：这里我们还需要用 akshare 查一下代码表，这个通常不会被封
        # ---------------------------------------------------------
        import akshare as ak
        all_industries = ak.stock_board_industry_name_em()
        target_sector_row = all_industries[all_industries['板块名称'] == industry_name]
        
        if target_sector_row.empty:
            logger.warning(f"找到行业 '{industry_name}'，但无法匹配到板块代码")
            return None
            
        sector_code = target_sector_row['板块代码'].values[0]
        
        # print(f"成功获取: {stock_code} -> {industry_name} ({sector_code})")
        
        return dict(sector_name=industry_name, sector_code=sector_code,stock_name=stock_name)

    except Exception as e:
        logger.exception(f"获取股票 {stock_code} 板块失败") # 使用 exception 打印详细信息
        return None