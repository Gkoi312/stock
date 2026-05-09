from sqlalchemy.orm import Session
from src.db.mappers.sector_mapper import SectorMapper
from src.db.models.sector import Sector, StockSectorMapping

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
        """构建映射对象，统一默认值"""
        return StockSectorMapping(
            sector_num     = sector.sector_num,
            sector_name    = sector.sector_name,
            sector_code    = sector.sector_code or '',
            stock_code     = stock_code,
            stock_name     = stock_name,
            is_core_member = False,
        )
