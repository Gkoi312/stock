import logging
from typing import List

from src.db import get_db_session
from src.db.mappers.sector_mapper import SectorMapper
from src.domain.sector.sector_domain import SectorDomain

logger = logging.getLogger(__name__)

_sector_mapper = SectorMapper()
_sector_domain = SectorDomain()


class StockApplication:
    """
    应用层：编排用例流程，持有事务边界。
    不含业务规则，不直接操作 ORM。
    """

    def query_all_sectors(self) -> List[dict]:
        """用例：获取所有板块列表"""
        with get_db_session() as session:
            sectors = _sector_mapper.get_all(session)
            return [
                {
                    "sector_num":  s.sector_num,
                    "sector_name": s.sector_name,
                    "sector_code": s.sector_code or '',
                }
                for s in sectors
            ]

    def update_stock_sectors(
        self,
        stock_code: str,
        stock_name: str,
        items: list,
    ) -> None:
        """
        用例：替换某只股票的所有板块映射。
        items 格式：[{"sector_num": int, "sector_name": str}, ...]
        """
        with get_db_session() as session:
            resolved = []
            for item in items:
                num  = item.get('sector_num')
                name = (item.get('sector_name') or '').strip()
                if not name:
                    continue
                try:
                    sector = _sector_domain.resolve(session, num, name)
                    resolved.append(sector)
                except ValueError as e:
                    logger.warning(f"跳过无效板块 {item}: {e}")

            _sector_mapper.delete_all_by_stock(session, stock_code)

            mappings = [
                _sector_domain.build_mapping(sector, stock_code, stock_name)
                for sector in resolved
            ]
            if mappings:
                _sector_mapper.insert_batch(session, mappings)

            logger.info(f"股票 {stock_code} 板块更新完成，共 {len(mappings)} 个")


# 模块级单例，app.py 直接 import 使用
stock_app = StockApplication()
