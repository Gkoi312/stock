import logging
from typing import List

from src.db import get_db_session
from src.domain.sector.sector_domain import SectorDomain

logger = logging.getLogger(__name__)

_sector_domain = SectorDomain()


class StockApplication:

    def query_all_sectors(self) -> List[dict]:
        with get_db_session() as session:
            return _sector_domain.get_all_sectors(session)

    def update_stock_sectors(
        self,
        stock_code: str,
        stock_name: str,
        items: list,
    ) -> None:
        with get_db_session() as session:
            count = _sector_domain.replace_mappings(session, stock_code, stock_name, items)
            logger.info(f"股票 {stock_code} 板块更新完成，共 {count} 个")


# 模块级单例，app.py 直接 import 使用
stock_app = StockApplication()
