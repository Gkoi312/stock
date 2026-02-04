 
import time
import random
import requests
from functools import wraps
from urllib.parse import urlparse
 
# 全局请求计数器与时间戳
request_log = []
 
def rate_limit(calls=2, period=1):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            now = time.time()
            # 清理过期记录
            request_log[:] = [t for t in request_log if now - t < period]
            
            if len(request_log) >= calls:
                sleep_time = period - (now - request_log[0])
                if sleep_time > 0:
                    print(f"触发限流，休眠{sleep_time:.2f}秒")
                    time.sleep(sleep_time + random.uniform(0.1, 0.5))
            
            result = func(*args, **kwargs)
            request_log.append(time.time())
            return result
        return wrapper
    return decorator
 
@rate_limit(calls=2, period=1)
def fetch_data(url, headers=None):
    default_headers = {
        'User-Agent': random.choice([
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'
        ]),
        'Accept': 'application/json',
        'Referer': 'https://data.eastmoney.com/'
    }
    if headers:
        default_headers.update(headers)
        
    try:
        resp = requests.get(url, headers=default_headers, timeout=10)
        if resp.status_code == 403:
            raise Exception("IP已被封禁，请检查出口IP状态")
        return resp.json()
    except Exception as e:
        print(f"请求失败: {e}")
        return None
def main():
    url = "https://push2.eastmoney.com/api/qt/stock/get?secid=1.600519&fields=f57,f58,f127"
    data = fetch_data(url)
    if data:
        print(data)

if __name__ == '__main__':
    main()