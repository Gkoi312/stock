import logging
from sqlalchemy.orm import Session
from src.db.mappers.sector_mapper import SectorMapper
from src.db.models.sector import Sector, StockSectorMapping

logger = logging.getLogger(__name__)
_sector_mapper = SectorMapper()


class SectorDomain:
    """
    板块领域层：只关心板块自身的业务规则。
    不持有事务，不知道 HTTP，方便单独测试。
    """

    def resolve(self, session: Session, sector_num: int, sector_name: str) -> Sector:
        """
        核心规则：
        - sector_num > 0  → 已有板块，按 num 查
        - sector_num <= 0 → 前端临时 ID（新板块），按 name 查；不存在则创建
        """
        name = (sector_name or '').strip()
        if not name:
            raise ValueError("sector_name 不能为空")

        if sector_num and sector_num > 0:
            sector = _sector_mapper.get_by_num(session, sector_num)
            if sector:
                return sector

        # 按名字查，找不到就新建
        sector = _sector_mapper.get_by_name(session, name)
        if not sector:
            sector = _sector_mapper.insert(session, Sector(sector_name=name))
        return sector

    def build_mapping(
        self,
        sector: Sector,
        stock_code: str,
        stock_name: str,
    ) -> StockSectorMapping:
        return StockSectorMapping(
            sector_num     = sector.sector_num,
            sector_name    = sector.sector_name,
            sector_code    = sector.sector_code or '',
            stock_code     = stock_code,
            stock_name     = stock_name,
            is_core_member = False,
        )

    def get_all_sectors(self, session: Session) -> list:
        return [
            {
                "sector_num":  s.sector_num,
                "sector_name": s.sector_name,
                "sector_code": s.sector_code or '',
            }
            for s in _sector_mapper.get_all(session)
        ]

    def replace_mappings(
        self,
        session: Session,
        stock_code: str,
        stock_name: str,
        items: list,
    ) -> int:
        """替换某只股票的所有板块映射，返回写入数量"""
        resolved = []
        for item in items:
            num  = item.get('sector_num')
            name = (item.get('sector_name') or '').strip()
            if not name:
                continue
            try:
                resolved.append(self.resolve(session, num, name))
            except ValueError as e:
                logger.warning(f"跳过无效板块 {item}: {e}")

        _sector_mapper.delete_all_by_stock(session, stock_code)

        mappings = [self.build_mapping(s, stock_code, stock_name) for s in resolved]
        if mappings:
            _sector_mapper.insert_batch(session, mappings)
        return len(mappings)
