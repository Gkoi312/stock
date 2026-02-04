# test_data_fetcher.py
import unittest
from data_fetcher import get_stock_sector

class TestDataFetcher(unittest.TestCase):
    def test_get_stock_sector_success(self):
        """测试成功获取股票板块信息"""
        stock_code = "601015"  # 茅台
        sectors = get_stock_sector(stock_code)
        self.assertIsNotNone(sectors)
        self.assertIsInstance(sectors, dict)
        self.assertTrue(len(sectors) > 0)
       

if __name__ == '__main__':
    unittest.main()
